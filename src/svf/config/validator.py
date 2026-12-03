"""
SVF Spacecraft Pre-Flight Validator

Validates a spacecraft YAML configuration before any simulation infrastructure
(DDS, models, tick source) is instantiated. Surfaces all configuration errors
as a structured list rather than crashing at tick 0.

Checks performed:
  - Duplicate equipment IDs (SVF-DEV-152)
  - Bus address conflicts: CAN IDs, SpW logical addresses, 1553 RT/SA (SVF-DEV-153)
  - Wiring overrides that reference undefined equipment
  - OBT parameter init file: existence and parse validity
  - Equipment IDs the OBC adapter and the dynamics model read and write
    (SVF-DEV-228): a warning when no instance of a sensor or actuator model
    has the ID whose ports they use, or (SVF-DEV-234) when a reaction wheel
    next to the dynamics model is not rw1, rw2 or rw3
  - The dynamics FMU (SVF-DEV-230): an error when the FMU a dynamics
    equipment would load is not found ('fmu:', SVF_DYNAMICS_FMU, or
    models/ of a repository checkout)

Usage:
    issues = SpacecraftValidator.from_file("spacecraft.yaml")
    if any(i.severity == "error" for i in issues):
        ...

    # Or raise on any error:
    SpacecraftValidator.validate_or_raise("spacecraft.yaml")

Implements: SVF-DEV-152, SVF-DEV-153, SVF-DEV-228, SVF-DEV-230, SVF-DEV-234
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ValidationIssue:
    """A single validation finding."""
    severity: str   # "error" | "warning"
    code: str       # machine-readable tag, e.g. "DUPLICATE_EQUIPMENT_ID"
    message: str    # human-readable description

    def __str__(self) -> str:
        return f"[{self.severity.upper()}] {self.code}: {self.message}"


class ValidationFailed(Exception):
    """Raised by validate_or_raise() when one or more errors are found."""

    def __init__(self, issues: list[ValidationIssue]) -> None:
        self.issues = issues
        errors = [i for i in issues if i.severity == "error"]
        lines = "\n".join(f"  {i}" for i in issues)
        super().__init__(
            f"{len(errors)} validation error(s):\n{lines}"
        )


# Equipment IDs whose ports OBCEmulatorAdapter uses (obc_emulator.py
# _send_sensor_frame and _parse_actuator; checkcons keeps the same mapping):
# model -> (accepted IDs, True for a sensor the adapter reads, False for an
# actuator it commands).
ADAPTER_EQUIPMENT_IDS: dict[str, tuple[tuple[str, ...], bool]] = {
    "magnetometer": (("mag",), True),
    "gyroscope": (("gyro",), True),
    "star_tracker": (("str1",), True),
    "magnetorquer": (("mtq",), False),
    "reaction_wheel": (("rw1", "rw2", "rw3"), False),
}


class SpacecraftValidator:
    """
    Pre-flight validator that works on the raw spacecraft YAML dict.
    No DDS participant, no model imports, no tick source required.
    """

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    @classmethod
    def from_file(cls, path: str | Path) -> list[ValidationIssue]:
        """Parse YAML and validate. Returns all issues found."""
        import yaml
        path = Path(path)
        with open(path) as f:
            cfg = yaml.safe_load(f) or {}
        return cls()._run(cfg, path.parent)

    @classmethod
    def validate_or_raise(cls, path: str | Path) -> None:
        """Like from_file() but raises ValidationFailed if any errors exist."""
        issues = cls.from_file(path)
        errors = [i for i in issues if i.severity == "error"]
        if errors:
            raise ValidationFailed(issues)

    # ------------------------------------------------------------------ #
    # Internal orchestration                                               #
    # ------------------------------------------------------------------ #

    def _run(
        self, cfg: dict[str, Any], base_dir: Path
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        self._check_duplicate_equipment_ids(cfg, issues)
        self._check_bus_address_conflicts(cfg, issues)
        self._check_wiring_overrides(cfg, issues)
        self._check_obt_param_file(cfg, base_dir, issues)
        self._check_fixed_port_ids(cfg, issues)
        self._check_dynamics_fmu(cfg, base_dir, issues)
        return issues

    # ------------------------------------------------------------------ #
    # Individual checks                                                    #
    # ------------------------------------------------------------------ #

    @classmethod
    def fixed_port_id_warnings(cls, cfg: dict[str, Any]) -> list[ValidationIssue]:
        """The equipment-ID warnings alone; SpacecraftLoader logs them at load."""
        issues: list[ValidationIssue] = []
        cls()._check_fixed_port_ids(cfg, issues)
        return issues

    def _check_fixed_port_ids(
        self, cfg: dict[str, Any], issues: list[ValidationIssue]
    ) -> None:
        """
        Warn when a model's ports do not match the fixed names another model
        uses. Ports follow the equipment ID, but OBCEmulatorAdapter fills the
        sensor frame from, and writes the actuator frame to, fixed names
        (ADAPTER_EQUIPMENT_IDS), and the dynamics model writes the true field
        as aocs.mag.true_*. A spacecraft that names these models otherwise
        runs, with zero, invalid data at the flight software.
        """
        by_model: dict[str, list[str]] = {}
        for eq in cfg.get("equipment", []):
            if eq.get("model") and eq.get("id"):
                by_model.setdefault(str(eq["model"]), []).append(str(eq["id"]))

        obsw = cfg.get("obsw") or {}
        if obsw and obsw.get("type", "pipe") in ("pipe", "socket"):
            for model, (ids, sensor) in ADAPTER_EQUIPMENT_IDS.items():
                present = by_model.get(model, [])
                if present and not set(present) & set(ids):
                    names = ", ".join(f"'{i}'" for i in present)
                    want = " or ".join(f"'{i}'" for i in ids)
                    effect = (f"fills the sensor frame from aocs.{ids[0]}.*, so the "
                              f"flight software gets no {model} data" if sensor else
                              f"writes the actuator frame to aocs.{ids[0]}.*, so the "
                              f"{model} gets no command from the flight software")
                    issues.append(ValidationIssue(
                        severity="warning",
                        code="OBC_ADAPTER_EQUIPMENT_ID",
                        message=f"{model} {names}: the OBC adapter {effect}. "
                                f"Name the {model} {want}.",
                    ))

        mags = by_model.get("magnetometer", [])
        if "dynamics" in by_model and mags and "mag" not in mags:
            issues.append(ValidationIssue(
                severity="warning",
                code="DYNAMICS_EQUIPMENT_ID",
                message=("the dynamics model writes the true field as "
                         "aocs.mag.true_*; magnetometer "
                         + ", ".join(f"'{i}'" for i in mags)
                         + " reads its own ID's ports, so it gets no truth "
                           "input. Name the magnetometer 'mag'."),
            ))

        wheels = by_model.get("reaction_wheel", [])
        axes = {"rw1": "x", "rw2": "y", "rw3": "z"}
        stray = [w for w in wheels if w not in axes]
        if "dynamics" in by_model and stray:
            issues.append(ValidationIssue(
                severity="warning",
                code="DYNAMICS_EQUIPMENT_ID",
                message=("the dynamics model takes the torque of reaction wheels "
                         "rw1, rw2 and rw3 (body x, y, z); reaction wheel "
                         + ", ".join(f"'{w}'" for w in stray)
                         + " is not one, so its torque does not reach the body."),
            ))

    def _check_dynamics_fmu(
        self, cfg: dict[str, Any], base_dir: Path, issues: list[ValidationIssue]
    ) -> None:
        """Error when a dynamics equipment's FMU would not be found at load."""
        from svf.models.dynamics.fmu.DynamicsFmu import find_dynamics_fmu

        for eq in cfg.get("equipment", []):
            if eq.get("model") != "dynamics":
                continue
            fmu = eq.get("fmu")
            try:
                find_dynamics_fmu(base_dir / str(fmu) if fmu is not None else None)
            except FileNotFoundError as exc:
                issues.append(ValidationIssue(
                    severity="error",
                    code="DYNAMICS_FMU_NOT_FOUND",
                    message=f"equipment '{eq.get('id')}': {exc}",
                ))

    def _check_duplicate_equipment_ids(
        self, cfg: dict[str, Any], issues: list[ValidationIssue]
    ) -> None:
        seen: set[str] = set()
        for eq in cfg.get("equipment", []):
            eq_id = eq.get("id")
            if not eq_id:
                continue
            if eq_id in seen:
                issues.append(ValidationIssue(
                    severity="error",
                    code="DUPLICATE_EQUIPMENT_ID",
                    message=f"Equipment id '{eq_id}' appears more than once.",
                ))
            seen.add(eq_id)

    def _check_bus_address_conflicts(
        self, cfg: dict[str, Any], issues: list[ValidationIssue]
    ) -> None:
        for bus in cfg.get("buses", []):
            bus_id   = bus.get("id", "<unnamed>")
            bus_type = bus.get("type", "")

            if bus_type == "can":
                self._check_can_conflicts(bus_id, bus, issues)
            elif bus_type == "spacewire":
                self._check_spw_conflicts(bus_id, bus, issues)
            elif bus_type == "mil1553":
                self._check_1553_conflicts(bus_id, bus, issues)

    def _check_can_conflicts(
        self,
        bus_id: str,
        bus: dict[str, Any],
        issues: list[ValidationIssue],
    ) -> None:
        seen: dict[Any, str] = {}
        for msg in bus.get("messages", []):
            can_id = msg.get("can_id")
            param  = msg.get("parameter", "?")
            if can_id is None:
                continue
            key = can_id
            if key in seen:
                issues.append(ValidationIssue(
                    severity="error",
                    code="BUS_ADDRESS_CONFLICT",
                    message=(
                        f"Bus '{bus_id}' (CAN): duplicate CAN ID "
                        f"{hex(can_id) if isinstance(can_id, int) else can_id!r} "
                        f" -  '{param}' conflicts with '{seen[key]}'."
                    ),
                ))
            else:
                seen[key] = param

    def _check_spw_conflicts(
        self,
        bus_id: str,
        bus: dict[str, Any],
        issues: list[ValidationIssue],
    ) -> None:
        seen: dict[Any, str] = {}
        for node in bus.get("nodes", []):
            raw_addr = node.get("logical_address")
            node_id  = node.get("node_id", "?")
            if raw_addr is None:
                continue
            addr = int(raw_addr, 0) if isinstance(raw_addr, str) else raw_addr
            if addr in seen:
                issues.append(ValidationIssue(
                    severity="error",
                    code="BUS_ADDRESS_CONFLICT",
                    message=(
                        f"Bus '{bus_id}' (SpaceWire): duplicate logical address "
                        f"{hex(addr)}  -  '{node_id}' conflicts with '{seen[addr]}'."
                    ),
                ))
            else:
                seen[addr] = node_id

    def _check_1553_conflicts(
        self,
        bus_id: str,
        bus: dict[str, Any],
        issues: list[ValidationIssue],
    ) -> None:
        seen: dict[tuple[int, int], str] = {}
        for mapping in bus.get("mappings", []):
            rt    = mapping.get("rt")
            sa    = mapping.get("sa")
            param = mapping.get("parameter", "?")
            if rt is None or sa is None:
                continue
            key = (int(rt), int(sa))
            if key in seen:
                issues.append(ValidationIssue(
                    severity="error",
                    code="BUS_ADDRESS_CONFLICT",
                    message=(
                        f"Bus '{bus_id}' (MIL-STD-1553): duplicate RT={key[0]} SA={key[1]} "
                        f" -  '{param}' conflicts with '{seen[key]}'."
                    ),
                ))
            else:
                seen[key] = param

    def _check_wiring_overrides(
        self, cfg: dict[str, Any], issues: list[ValidationIssue]
    ) -> None:
        valid_ids: set[str] = {
            eq["id"] for eq in cfg.get("equipment", []) if "id" in eq
        }
        for bus in cfg.get("buses", []):
            if "id" in bus:
                valid_ids.add(bus["id"])
        if cfg.get("obsw"):
            valid_ids.add("obc")

        for override in cfg.get("wiring", {}).get("overrides", []):
            for direction in ("from", "to"):
                ref = override.get(direction, "")
                eq_id = ref.split(".", 1)[0] if ref else ""
                if eq_id and eq_id not in valid_ids:
                    issues.append(ValidationIssue(
                        severity="error",
                        code="UNKNOWN_EQUIPMENT_REF",
                        message=(
                            f"Wiring override {direction}='{ref}': "
                            f"equipment '{eq_id}' is not defined."
                        ),
                    ))

    def _check_obt_param_file(
        self,
        cfg: dict[str, Any],
        base_dir: Path,
        issues: list[ValidationIssue],
    ) -> None:
        obt_path = cfg.get("simulation", {}).get("obt_init_file")
        if obt_path is None:
            return

        resolved = base_dir / obt_path
        if not resolved.exists():
            issues.append(ValidationIssue(
                severity="error",
                code="FILE_NOT_FOUND",
                message=(
                    f"simulation.obt_init_file: file not found: {resolved}"
                ),
            ))
            return

        try:
            from svf.sim.obt_param_file import ObtParamFile
            ObtParamFile.load(resolved)
        except ValueError as e:
            issues.append(ValidationIssue(
                severity="error",
                code="OBT_PARAM_FILE_INVALID",
                message=str(e),
            ))
