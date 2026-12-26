#!/usr/bin/env python3
"""
srdb_consistency_check.py  -  Cross-repository SRDB consistency checker.

Verifies five things:

  1. WIRE PROTOCOL STRUCT ALIGNMENT
     obsw_sensor_frame_t fields (C, openobsw) vs SVF ParameterStore
     keys used in OBCEmulatorAdapter._send_sensor_frame().
     obsw_actuator_frame_t fields (C) vs CommandStore keys injected in
     OBCEmulatorAdapter._parse_actuator().
     A field rename on either side silently produces zeros on the other.
     With --obsw the C structs are read from sim/sensor_inject.h only,
     the header openobsw generates its ICD from.

  2. REQUIREMENT ORPHAN DETECTION  (complements check_coverage.py)
     check_coverage.py checks REQUIREMENTS.md → traceability.txt.
     This tool checks the opposite direction:
       tests/ @pytest.mark.requirement("ID")  →  REQUIREMENTS.md
       source  Implements: ID                 →  REQUIREMENTS.md
     IDs used in code but absent from REQUIREMENTS.md are flagged.
     These are invisible to checkcov and represent ungoverned requirements.

  3. HARDWARE PROFILE KEY SYMMETRY
     Every profile in mission_mysat1/hardware_profiles/ should also
     exist in srdb/hardware/ (bundled). Missing bundled profiles mean
     mission configs fail on a clean install.

  4. S5 MODE-EVENT MAPPING
     OBCEmulatorAdapter takes a mode hint from openobsw's mode-transition
     events (S5_MODE_EVENTS). The event IDs are checked against the table
     here and, with --obsw, against openobsw's srdb/data/events.yaml, so a
     renumbered or removed event does not leave the adapter keyed on an ID
     nothing emits.

  5. HOUSEKEEPING SET LAYOUTS
     OBCEmulatorAdapter decodes every TM(3,25) set with the layout in
     src/svf/data/srdb/hk_sets.yaml. With --obsw, set IDs, parameter order
     and types are checked against openobsw's hk_sets.yaml and
     parameters.yaml, so a parameter added to or retyped in a set does not
     shift every value after it unnoticed.

  6. COMPATIBILITY PIN
     docs/compatibility.yaml (the source of the compatibility page) and the
     README compatibility table must name the openobsw release pinned in
     .openobsw-version and the wire protocol of the adapter. With --obsw on
     a git checkout, a checkout that is not at the pinned tag is a warning.

Usage:
    python tools/srdb_consistency_check.py [--obsw ../openobsw] [--verbose]

    --obsw    Path to openobsw repo root (optional).
              When provided, struct field names are read from C headers
              and cross-checked against the Python packer.
              When omitted, only the Python-side mapping is checked.

Exit codes:
    0   All checks passed
    1   One or more errors found
    2   Tool error (missing paths)
"""

from __future__ import annotations

import argparse
import ast
import re
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# ──────────────────────────────────────────────────────────────────────────────
# Ground-truth mapping tables
#
# Derived directly from reading obc_emulator.py, magnetometer.py,
# gyroscope.py, and star_tracker.py in the actual codebase.
# ──────────────────────────────────────────────────────────────────────────────

# obsw_sensor_frame_t field → ParameterStore key read in _send_sensor_frame()
# Format: "<3fB4fB3fBfhB"  (wire protocol v4 and v5, 50 bytes, little-endian packed)
SENSOR_FRAME_FIELD_TO_SVF_PORT: dict[str, str] = {
    "mag_x":     "aocs.mag.field_x",
    "mag_y":     "aocs.mag.field_y",
    "mag_z":     "aocs.mag.field_z",
    "mag_valid": "aocs.mag.status",           # > 0.5 → valid=1
    "st_q_w":    "aocs.str1.quaternion_w",
    "st_q_x":    "aocs.str1.quaternion_x",
    "st_q_y":    "aocs.str1.quaternion_y",
    "st_q_z":    "aocs.str1.quaternion_z",
    "st_valid":  "aocs.str1.validity",        # > 0.5 → valid=1
    "gyro_x":    "aocs.gyro.rate_x",
    "gyro_y":    "aocs.gyro.rate_y",
    "gyro_z":    "aocs.gyro.rate_z",
    "gyro_valid":"aocs.gyro.status",          # > 0.5 → valid=1
    "sim_time":  "<sim_time_arg>",            # passed as t argument, not from store
    "obc_temperature_raw": "dhs.obc_thermal.temperature_raw",  # int16 raw counts
    "thermal_valid":       "dhs.obc_thermal.status",           # > 0.5 → valid=1
}

# obsw_actuator_frame_t field → CommandStore key injected in _parse_actuator()
# Format: "<6fBf3f"  (wire protocol v5, 41 bytes, little-endian packed);
# v4 ends after sim_time (29 bytes).
ACTUATOR_FRAME_FIELD_TO_CMDSTORE_KEY: dict[str, str] = {
    "mtq_dipole_x": "aocs.mtq.dipole_x",
    "mtq_dipole_y": "aocs.mtq.dipole_y",
    "mtq_dipole_z": "aocs.mtq.dipole_z",
    "rw_torque_x":  "aocs.rw1.torque_cmd",
    "rw_torque_y":  "aocs.rw2.torque_cmd",
    "rw_torque_z":  "aocs.rw3.torque_cmd",
    "controller":   "<controller_byte>",      # internal, not injected as float
    "sim_time":     "<sim_time_t_arg>",       # passed as t= argument
    "thrust_x":     "<thrust_unused>",        # decoded only, until opensvf#248
    "thrust_y":     "<thrust_unused>",
    "thrust_z":     "<thrust_unused>",
}

# Fields wire protocol v5 added. An openobsw that speaks v4 has none of them;
# one that has only some of them matches no version (SVF-DEV-238).
ACTUATOR_V5_FIELDS = ("thrust_x", "thrust_y", "thrust_z")

# Expected struct sizes
# Sizes are fixed by openobsw sim/sensor_inject.h (_Static_assert there);
# deriving them from the format strings would make the check vacuous.
_SENSOR_FMT            = "<3fB4fB3fBfhB"
_ACTUATOR_FMT          = "<6fBf3f"
EXPECTED_SENSOR_SIZE   = 50  # wire protocol v4 (openobsw v0.19) and v5
EXPECTED_ACTUATOR_SIZE = 41  # wire protocol v5 (openobsw#182); v4 has 29

# Sensor model output ports  -  what each model declares as OUT ports.
# Verified against the actual PortDefinition() calls in each model file.
SENSOR_MODEL_OUTPUT_PORTS: dict[str, list[str]] = {
    "magnetometer": [
        "aocs.mag.field_x", "aocs.mag.field_y", "aocs.mag.field_z",
        "aocs.mag.status",
    ],
    "gyroscope": [
        "aocs.gyro.rate_x",   "aocs.gyro.rate_y",   "aocs.gyro.rate_z",
        "aocs.gyro.temperature", "aocs.gyro.status",
    ],
    "star_tracker": [
        "aocs.str1.quaternion_w", "aocs.str1.quaternion_x",
        "aocs.str1.quaternion_y", "aocs.str1.quaternion_z",
        "aocs.str1.validity",     "aocs.str1.mode",
        "aocs.str1.temperature",  "aocs.str1.acquisition_progress",
    ],
    "obc_thermal": [
        "dhs.obc_thermal.temperature_raw", "dhs.obc_thermal.status",
    ],
}

# Requirement IDs referenced in code that are NOT yet in REQUIREMENTS.md.
# These are post-M23 additions that bypassed the requirements-first process.
# Document a justification for each. They produce warnings, not errors,
# since they're expected to be backfilled into REQUIREMENTS.md.
KNOWN_UNGOVERNED: dict[str, str] = {
    # Post-M23 additions  -  implemented before REQUIREMENTS.md entry was written.
    # Each needs a proper requirement definition in REQUIREMENTS.md.
    "SVF-DEV-100": "ZynqMP SIL validation (aarch64 + QEMU)  -  post-M23, needs REQUIREMENTS.md entry",
    "SVF-DEV-101": "Renode ZynqMP socket SIL  -  post-M23, needs REQUIREMENTS.md entry",
    "SVF-DEV-110": "SpacecraftLoader / spacecraft YAML DSL  -  post-M23, needs REQUIREMENTS.md entry",
    "SVF-DEV-120": "Monte Carlo runner  -  post-M23, needs REQUIREMENTS.md entry",
    "SVF-DEV-121": "CampaignRunner + CampaignReport  -  post-M23, needs REQUIREMENTS.md entry",
    "SVF-DEV-122": "HTML report generation (generate_html_report)  -  post-M23, needs REQUIREMENTS.md entry",
    "SVF-DEV-130": "HardwareProfile bundled search order  -  post-M23, needs REQUIREMENTS.md entry",
    "SVF-DEV-131": "ParameterMonitor / temporal assertion  -  post-M23, needs REQUIREMENTS.md entry",
    "SVF-DEV-132": "EquipmentFaultEngine  -  post-M23, needs REQUIREMENTS.md entry",
    # Functional area IDs missing from REQUIREMENTS.md
    "PCDU-001": "PCDU LCL switching  -  implemented in pcdu.py, missing [PCDU] section in REQUIREMENTS.md",
    "PCDU-002": "PCDU MPPT efficiency model  -  implemented in pcdu.py, missing [PCDU] section",
    "PCDU-003": "PCDU UVLO protection  -  implemented in pcdu.py, missing [PCDU] section",
    "PCDU-004": "PCDU power accounting  -  implemented in pcdu.py, missing [PCDU] section",
    "GAP-014":  "SVF CLI (svf run/campaign/check/profiles)  -  implemented in cli.py, missing GAP requirement",
}


# ──────────────────────────────────────────────────────────────────────────────
# Result collector
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class CheckResult:
    errors:   list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    info:     list[str] = field(default_factory=list)

    def error(self, msg: str)   -> None: self.errors.append(msg)
    def warn(self, msg: str)    -> None: self.warnings.append(msg)
    def note(self, msg: str)    -> None: self.info.append(msg)
    def ok(self)                -> bool: return len(self.errors) == 0

    def print_report(self, verbose: bool = False) -> None:
        width = 72
        print("=" * width)
        print("  SRDB Cross-Repository Consistency Report")
        print("=" * width)

        if self.errors:
            print(f"\n❌  ERRORS ({len(self.errors)})  -  will cause silent failures:\n")
            for e in self.errors:
                print(f"    {e}")

        if self.warnings:
            print(f"\n⚠️   WARNINGS ({len(self.warnings)}):\n")
            for w in self.warnings:
                print(f"    {w}")

        if verbose and self.info:
            print(f"\nℹ️   INFO ({len(self.info)}):\n")
            for i in self.info:
                print(f"    {i}")

        print()
        if self.ok():
            print("✅  All checks passed.")
        else:
            print(f"❌  {len(self.errors)} error(s)  -  see above.")
        print("=" * width)


# ──────────────────────────────────────────────────────────────────────────────
# Check 1: Wire protocol struct sizes
# ──────────────────────────────────────────────────────────────────────────────

def check_struct_sizes(result: CheckResult) -> None:
    """
    Verify Python struct format strings produce the correct sizes.

    obsw_sensor_frame_t layout (wire protocol v4 and v5, 50 bytes, #pragma pack(push,1)):
      float mag_x, mag_y, mag_z       → 12
      uint8_t mag_valid               →  1
      float st_q_w, st_q_x, st_q_y, st_q_z → 16
      uint8_t st_valid                →  1
      float gyro_x, gyro_y, gyro_z   → 12
      uint8_t gyro_valid              →  1
      float sim_time                  →  4
      int16_t obc_temperature_raw     →  2
      uint8_t thermal_valid           →  1
      Total                           → 50

    obsw_actuator_frame_t layout (wire protocol v5, 41 bytes):
      float mtq_dipole_x/y/z          → 12
      float rw_torque_x/y/z           → 12
      uint8_t controller              →  1
      float sim_time                  →  4
      float thrust_x/y/z              → 12  (not in v4: 29 bytes)
      Total                           → 41

    If the C struct gains a new field (e.g. CSS sun vector for ZynqMP),
    the Python format string in obc_emulator.py must be updated to match.
    Update EXPECTED_*_SIZE and the format strings here too.
    """
    sensor_size   = struct.calcsize(_SENSOR_FMT)
    actuator_size = struct.calcsize(_ACTUATOR_FMT)

    result.note(
        f"[STRUCT] sensor_frame_t '{_SENSOR_FMT}' "
        f"→ {sensor_size} bytes (expected {EXPECTED_SENSOR_SIZE})"
    )
    result.note(
        f"[STRUCT] actuator_frame_t '{_ACTUATOR_FMT}' "
        f"→ {actuator_size} bytes (expected {EXPECTED_ACTUATOR_SIZE})"
    )

    if sensor_size != EXPECTED_SENSOR_SIZE:
        result.error(
            f"[STRUCT] sensor_frame_t size mismatch: "
            f"Python={sensor_size} bytes, expected={EXPECTED_SENSOR_SIZE} bytes. "
            f"Update _SENSOR_FMT in obc_emulator.py to match the C struct."
        )

    if actuator_size != EXPECTED_ACTUATOR_SIZE:
        result.error(
            f"[STRUCT] actuator_frame_t size mismatch: "
            f"Python={actuator_size} bytes, expected={EXPECTED_ACTUATOR_SIZE} bytes. "
            f"Update _ACTUATOR_FMT in obc_emulator.py to match the C struct."
        )


# ──────────────────────────────────────────────────────────────────────────────
# Check 2: Wire protocol mapping vs. actual obc_emulator.py
# ──────────────────────────────────────────────────────────────────────────────

def check_wire_protocol_python_side(
    svf_root: Path,
    result: CheckResult,
) -> None:
    """
    Read obc_emulator.py and verify that:
      - Every port in SENSOR_FRAME_FIELD_TO_SVF_PORT is actually store.read()
        in _send_sensor_frame().
      - Every key in ACTUATOR_FRAME_FIELD_TO_CMDSTORE_KEY is actually
        cmd_store.inject()'ed in _parse_actuator().

    This self-validates the mapping table  -  if the implementation is updated
    without updating this script, the script will flag it rather than silently
    reporting false positives.
    """
    emulator_py = svf_root / "src" / "svf" / "models" / "dhs" / "obc_emulator.py"
    if not emulator_py.exists():
        result.warn(
            f"[WIRE] {emulator_py.relative_to(svf_root)} not found  -  "
            f"skipping Python-side verification"
        )
        return

    text = emulator_py.read_text(encoding="utf-8")

    # Extract store read keys (both _read() helper and direct store.read())
    sensor_store_reads: set[str] = set()
    sensor_store_reads |= set(re.findall(r'_read\("([^"]+)"', text))
    sensor_store_reads |= set(re.findall(r'self\._store\.read\("([^"]+)"', text))

    for c_field, svf_port in SENSOR_FRAME_FIELD_TO_SVF_PORT.items():
        if svf_port.startswith("<"):
            continue
        if svf_port not in sensor_store_reads:
            result.error(
                f"[WIRE/sensor] Mapping table says '{c_field}' → '{svf_port}' "
                f"but that key is NOT present in obc_emulator.py store reads. "
                f"Either the implementation changed or SENSOR_FRAME_FIELD_TO_SVF_PORT "
                f"needs updating."
            )

    # Extract CommandStore inject keys
    actuator_inject_keys: set[str] = set(
        re.findall(r'self\._command_store\.inject\("([^"]+)"', text)
    )

    for c_field, cmd_key in ACTUATOR_FRAME_FIELD_TO_CMDSTORE_KEY.items():
        if cmd_key.startswith("<"):
            continue
        if cmd_key not in actuator_inject_keys:
            result.error(
                f"[WIRE/actuator] Mapping table says '{c_field}' → '{cmd_key}' "
                f"but that key is NOT injected in obc_emulator.py _parse_actuator(). "
                f"Either the implementation changed or ACTUATOR_FRAME_FIELD_TO_CMDSTORE_KEY "
                f"needs updating."
            )

    result.note(
        f"[WIRE] Python obc_emulator.py: "
        f"{len(sensor_store_reads)} store reads, "
        f"{len(actuator_inject_keys)} inject calls"
    )


# ──────────────────────────────────────────────────────────────────────────────
# Check 3: C struct field names (optional, requires --obsw)
# ──────────────────────────────────────────────────────────────────────────────

_C_FIELD_RE = re.compile(
    r"""^\s+(?:float|u?int(?:8|16|32)_t)\s+(\w+)\s*;""",
    re.MULTILINE,
)


def _extract_c_struct_fields_from_text(c_text: str, struct_name: str) -> set[str]:
    """
    Find a named typedef struct and extract its field names.

    Uses backward brace-counting from the closing '} struct_name;' rather
    than a forward DOTALL regex. This is correct even in concatenated files
    (gitingest snapshots) where a greedy DOTALL pattern would absorb fields
    from many preceding structs before reaching the target name.
    """
    # Locate '} struct_name;'
    close_re = re.compile(rf'\}}\s*{re.escape(struct_name)}\s*;')
    m = close_re.search(c_text)
    if not m:
        return set()

    close_pos = m.start()

    # Walk backwards through the text counting braces to find the matching '{'
    prefix = c_text[:close_pos]
    depth  = 1
    pos    = len(prefix) - 1
    open_pos = -1

    while pos >= 0 and depth > 0:
        ch = prefix[pos]
        if ch == '}':
            depth += 1
        elif ch == '{':
            depth -= 1
            if depth == 0:
                open_pos = pos
        pos -= 1

    if open_pos < 0:
        return set()

    struct_body = c_text[open_pos + 1 : close_pos]
    return set(_C_FIELD_RE.findall(struct_body))


# The frame structs are read from this file only. openobsw keeps other copies
# (contrib/svf_protocol/obsw_svf_protocol.h, renode/proto.py, sim/wire_proto.py)
# and checks them against this one in its own CI; it generates its ICD from it.
CANONICAL_FRAME_HEADER = Path("sim") / "sensor_inject.h"


def _find_struct_in_headers(
    obsw_root: Path,
    struct_name: str,
    result: CheckResult,
) -> tuple[set[str], str]:
    """
    Read struct_name from openobsw's canonical frame header.

    Returns (fields, header path relative to obsw_root), or (set(), "")
    when the header is missing or does not define the struct.
    """
    header = obsw_root / CANONICAL_FRAME_HEADER
    if not header.is_file():
        result.warn(
            f"[WIRE/C] {CANONICAL_FRAME_HEADER} not found under {obsw_root}. "
            f"Point --obsw at the openobsw repository root."
        )
        return set(), ""
    fields = _extract_c_struct_fields_from_text(
        header.read_text(encoding="utf-8", errors="replace"), struct_name)
    return (fields, str(CANONICAL_FRAME_HEADER)) if fields else (set(), "")


def check_wire_protocol_c_side(
    obsw_root: Path,
    result: CheckResult,
) -> None:
    """
    Parse openobsw C headers for actual struct field names and verify
    they match the mapping tables. Catches field renames in openobsw
    that weren't propagated to the SVF packer.

    obsw_root may be:
      - A directory (real openobsw checkout)  -  searched recursively
      - A .txt file (gitingest snapshot)  -  searched directly

    In single-workspace environments (Firebase IDX, GitHub Codespaces)
    where both repos can't coexist, pass the gitingest snapshot:
      --obsw path/to/lipofefeyt-openobsw-*.txt
    """
    # If a .txt snapshot was passed directly, wrap it as a single-file "root"
    if obsw_root.is_file():
        if obsw_root.suffix == ".txt":
            result.note(f"[WIRE/C] Using gitingest snapshot: {obsw_root.name}")
            # Create a temporary directory with the .txt as the only file to search
            # Actually just call _find_struct directly on the file
            sensor_fields  = _extract_c_struct_fields_from_text(
                obsw_root.read_text(encoding="utf-8", errors="replace"),
                "obsw_sensor_frame_t",
            )
            actuator_fields = _extract_c_struct_fields_from_text(
                obsw_root.read_text(encoding="utf-8", errors="replace"),
                "obsw_actuator_frame_t",
            )
            sensor_src   = obsw_root.name if sensor_fields else ""
            actuator_src = obsw_root.name if actuator_fields else ""
        else:
            result.warn(
                f"[WIRE/C] --obsw points to a file that is not a .txt snapshot: "
                f"{obsw_root}. Pass a directory or a gitingest .txt file."
            )
            return
    elif not obsw_root.exists():
        result.warn(
            f"[WIRE/C] --obsw path does not exist: {obsw_root}. "
            f"In single-workspace environments pass a gitingest snapshot: "
            f"--obsw path/to/lipofefeyt-openobsw-*.txt"
        )
        return
    else:
        sensor_fields, sensor_src = _find_struct_in_headers(
            obsw_root, "obsw_sensor_frame_t", result
        )
        actuator_fields, actuator_src = _find_struct_in_headers(
            obsw_root, "obsw_actuator_frame_t", result
        )

    if not sensor_fields:
        result.warn(
            f"[WIRE/C] Could not parse obsw_sensor_frame_t from "
            f"{CANONICAL_FRAME_HEADER}."
        )
    else:
        result.note(
            f"[WIRE/C] obsw_sensor_frame_t found in {sensor_src}: "
            f"{sorted(sensor_fields)}"
        )
        for c_field in SENSOR_FRAME_FIELD_TO_SVF_PORT:
            if c_field not in sensor_fields:
                result.error(
                    f"[WIRE/C] C field '{c_field}' in mapping table "
                    f"does NOT exist in obsw_sensor_frame_t. "
                    f"Renamed in openobsw without updating SVF?"
                )
        for c_field in sensor_fields:
            if c_field not in SENSOR_FRAME_FIELD_TO_SVF_PORT:
                result.warn(
                    f"[WIRE/C] obsw_sensor_frame_t has field '{c_field}' "
                    f"with no entry in SENSOR_FRAME_FIELD_TO_SVF_PORT. "
                    f"SVF packer will not include it  -  add mapping if needed."
                )

    if not actuator_fields:
        result.warn(
            f"[WIRE/C] Could not parse obsw_actuator_frame_t from "
            f"{CANONICAL_FRAME_HEADER}."
        )
    else:
        result.note(
            f"[WIRE/C] obsw_actuator_frame_t found in {actuator_src}: "
            f"{sorted(actuator_fields)}"
        )
        v4 = not any(f in actuator_fields for f in ACTUATOR_V5_FIELDS)
        if v4:
            result.note("[WIRE/C] obsw_actuator_frame_t has no thrust fields: "
                        "wire protocol v4")
        for c_field in ACTUATOR_FRAME_FIELD_TO_CMDSTORE_KEY:
            if v4 and c_field in ACTUATOR_V5_FIELDS:
                continue
            if c_field not in actuator_fields:
                result.error(
                    f"[WIRE/C] C field '{c_field}' in mapping table "
                    f"does NOT exist in obsw_actuator_frame_t."
                )
        for c_field in actuator_fields:
            if c_field not in ACTUATOR_FRAME_FIELD_TO_CMDSTORE_KEY:
                result.warn(
                    f"[WIRE/C] obsw_actuator_frame_t has field '{c_field}' "
                    f"with no entry in ACTUATOR_FRAME_FIELD_TO_CMDSTORE_KEY."
                )


# ──────────────────────────────────────────────────────────────────────────────
# Check 4: Sensor producer/consumer symmetry
# ──────────────────────────────────────────────────────────────────────────────

def check_sensor_producer_consumer_symmetry(
    svf_root: Path,
    result: CheckResult,
) -> None:
    """
    Verify that every ParameterStore port the emulator reads has a
    declared producer in the sensor model output port lists.

    If a sensor model renames an output (e.g. aocs.mag.field_x →
    aocs.mag.b_x), the emulator reads the old name and gets None from
    the store, which becomes 0.0 in the packed frame  -  the C OBSW sees
    an all-zero magnetic field and b-dot produces no output. No error
    is raised anywhere. This check catches that class of bug.
    """
    all_producer_ports: set[str] = set()
    for ports in SENSOR_MODEL_OUTPUT_PORTS.values():
        all_producer_ports.update(ports)

    missing_producers = []
    for c_field, svf_port in SENSOR_FRAME_FIELD_TO_SVF_PORT.items():
        if svf_port.startswith("<"):
            continue
        if svf_port not in all_producer_ports:
            missing_producers.append((c_field, svf_port))
            result.error(
                f"[SEN] Emulator reads '{svf_port}' (for C field '{c_field}') "
                f"but no sensor model declares it as an OUT port. "
                f"ParameterStore will return None → 0.0 in sensor frame → "
                f"silent zeros in the OBSW."
            )

    if not missing_producers:
        result.note(
            f"[SEN] All {len(SENSOR_FRAME_FIELD_TO_SVF_PORT)} sensor frame "
            f"ports have declared producers ✓"
        )

    # Also verify by reading the actual model source (if available)
    models_dirs = [svf_root / "src" / "svf" / "models" / d for d in ("aocs", "dhs")]
    if all(d.exists() for d in models_dirs):
        _verify_ports_in_source(models_dirs, all_producer_ports, result)


def _verify_ports_in_source(
    model_dirs: list[Path],
    expected_ports: set[str],
    result: CheckResult,
) -> None:
    """
    Check that every expected output port actually appears in a
    PortDefinition(..., PortDirection.OUT) call in the model source.
    Catches the table being stale relative to the code.
    """
    port_def_re = re.compile(
        r'PortDefinition\(\s*(?:"([^"]+)"|([A-Z_]+_PORT)),\s*PortDirection\.OUT'
    )
    const_re = re.compile(r'^([A-Z_]+_PORT)\s*=\s*"([^"]+)"', re.MULTILINE)
    declared_out_ports: set[str] = set()
    for model_dir in model_dirs:
        for py_file in model_dir.glob("*.py"):
            text = py_file.read_text(encoding="utf-8")
            consts = dict(const_re.findall(text))
            for literal, const in port_def_re.findall(text):
                port = literal or consts.get(const, "")
                if port:
                    declared_out_ports.add(port)

    for port in expected_ports:
        if port not in declared_out_ports:
            result.warn(
                f"[SEN] '{port}' is in SENSOR_MODEL_OUTPUT_PORTS table "
                f"but NOT found as PortDirection.OUT in any AOCS or DHS model source. "
                f"Update SENSOR_MODEL_OUTPUT_PORTS if the model was refactored."
            )

    result.note(
        f"[SEN] AOCS and DHS model sources declare {len(declared_out_ports)} OUT ports"
    )


# ──────────────────────────────────────────────────────────────────────────────
# Check 5: Requirement orphan detection
# ──────────────────────────────────────────────────────────────────────────────

_MARK_RE       = re.compile(r'@pytest\.mark\.requirement\("([^"]+)"')
_IMPLEMENTS_RE = re.compile(r'Implements:\s*((?:SVF-DEV-\d+|[A-Z0-9]+-\d+)'
                            r'(?:,\s*(?:SVF-DEV-\d+|[A-Z0-9]+-\d+))*)')


def _parse_requirements_md_ids(req_file: Path) -> set[str]:
    text = req_file.read_text(encoding="utf-8")
    return set(re.findall(r'\*\*([A-Z0-9][A-Z0-9_\-]+-\d+)\*\*', text))


def _parse_test_requirement_refs(tests_root: Path) -> dict[str, list[str]]:
    refs: dict[str, list[str]] = {}
    for py_file in tests_root.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        pending: list[str] = []
        for line in text.splitlines():
            m = _MARK_RE.search(line)
            if m:
                pending.append(m.group(1))
            elif pending:
                nm = re.match(r"\s*(?:def|class)\s+(\w+)", line)
                if nm:
                    label = f"{py_file.name}::{nm.group(1)}"
                    for req_id in pending:
                        refs.setdefault(req_id, []).append(label)
                    pending = []
                elif line.strip() and not line.strip().startswith(("#", "@")):
                    pending = []
    return refs


def _parse_implements_refs(src_root: Path) -> dict[str, list[str]]:
    refs: dict[str, list[str]] = {}
    for py_file in src_root.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        for m in _IMPLEMENTS_RE.finditer(text):
            for req_id in re.findall(r'[A-Z][A-Z0-9_\-]+-\d+', m.group(1)):
                refs.setdefault(req_id, []).append(py_file.name)
    return refs


def check_requirement_orphans(
    svf_root: Path,
    result: CheckResult,
) -> None:
    """
    Identify requirement IDs referenced in code but missing from REQUIREMENTS.md.

    check_coverage.py (checkcov) only checks one direction:
      REQUIREMENTS.md BASELINED/IMPLEMENTED → results/traceability.txt

    This check covers the opposite direction:
      code @pytest.mark.requirement / Implements: → REQUIREMENTS.md

    An ID that exists in tests but not in REQUIREMENTS.md is invisible to
    checkcov. It won't be caught by the CI gate and represents work that
    was done without a governing requirement  -  the V&V claim is unfounded.

    Known post-M23 IDs are listed in KNOWN_UNGOVERNED. They produce warnings
    (not errors) since they're expected to be backfilled. Any new unknown ID
    is an error.
    """
    req_file = svf_root / "REQUIREMENTS.md"
    if not req_file.exists():
        result.warn("[REQ] REQUIREMENTS.md not found  -  skipping orphan check")
        return

    defined_ids   = _parse_requirements_md_ids(req_file)
    test_refs     = _parse_test_requirement_refs(svf_root / "tests")
    src_refs      = _parse_implements_refs(svf_root / "src")

    all_code_refs: dict[str, list[str]] = {}
    for req_id, locs in test_refs.items():
        all_code_refs.setdefault(req_id, []).extend(locs)
    for req_id, locs in src_refs.items():
        all_code_refs.setdefault(req_id, []).extend(locs)

    result.note(
        f"[REQ] {len(defined_ids)} IDs in REQUIREMENTS.md, "
        f"{len(all_code_refs)} unique IDs referenced in code"
    )

    n_unknown = 0
    n_known   = 0

    for req_id, locations in sorted(all_code_refs.items()):
        if req_id in defined_ids:
            continue   # governed  -  covered by checkcov
        if req_id in KNOWN_UNGOVERNED:
            n_known += 1
            result.warn(
                f"[REQ] '{req_id}' used in code but not in REQUIREMENTS.md "
                f"(known post-M23: {KNOWN_UNGOVERNED[req_id]})"
            )
        else:
            n_unknown += 1
            result.error(
                f"[REQ] '{req_id}' used in code but NOT in REQUIREMENTS.md "
                f"and NOT in KNOWN_UNGOVERNED. "
                f"Add a requirement definition, or add to KNOWN_UNGOVERNED "
                f"with a justification. First seen: {locations[0]}"
            )

    result.note(
        f"[REQ] Orphan summary: "
        f"{n_unknown} ungoverned (unexpected), "
        f"{n_known} known post-M23 (needs backfill into REQUIREMENTS.md). "
        f"REQUIREMENTS.md→test coverage is handled by tools/check_coverage.py."
    )


# ──────────────────────────────────────────────────────────────────────────────
# Check 6: Hardware profile symmetry
# ──────────────────────────────────────────────────────────────────────────────

def check_hardware_profile_symmetry(
    svf_root: Path,
    result: CheckResult,
) -> None:
    """
    Every profile in mission_mysat1/hardware_profiles/ should exist in
    srdb/hardware/ (the profiles bundled with opensvf).

    If a profile is only in the mission directory, it works on the developer's
    machine but fails on a clean install or in CI when mission_mysat1 configs
    reference it by name. The HardwareProfile search order is:
      1. srdb/hardware/ (bundled)
      2. obsw-srdb package
      3. Explicit hardware_dir argument
    """
    mission_dir = svf_root / "mission_mysat1" / "hardware_profiles"
    # The hardware_profile.py search uses mission_mysat1/hardware_profiles/ as
    # the "bundled" path. srdb/hardware/ is the intended future home per the
    # architecture doc, but does not currently exist.
    # We check both locations and report clearly which is active.
    bundled_dir_arch   = svf_root / "srdb" / "hardware"           # future home
    bundled_dir_actual = svf_root / "mission_mysat1" / "hardware_profiles"  # current

    # Use whichever exists; prefer srdb/hardware/ if both exist
    if bundled_dir_arch.exists():
        bundled_dir = bundled_dir_arch
        result.note("[PROFILE] Using srdb/hardware/ as bundled profile directory")
    elif bundled_dir_actual.exists():
        bundled_dir = bundled_dir_actual
        result.note(
            "[PROFILE] Bundled profiles are in mission_mysat1/hardware_profiles/ "
            "(srdb/hardware/ not yet created  -  see architecture doc)"
        )
    else:
        result.warn(
            "[PROFILE] No bundled hardware profile directory found. "
            "Neither srdb/hardware/ nor mission_mysat1/hardware_profiles/ exists. "
            "HardwareProfile search will fall through to obsw-srdb package only."
        )
        return

    if not mission_dir.exists():
        result.note("[PROFILE] mission_mysat1/hardware_profiles/ not found  -  skipping symmetry check")
        return

    mission_profiles = {p.name for p in mission_dir.glob("*.yaml")}
    bundled_profiles = {p.name for p in bundled_dir.glob("*.yaml")}

    result.note(
        f"[PROFILE] {len(mission_profiles)} mission profiles, "
        f"{len(bundled_profiles)} bundled profiles"
    )

    for name in sorted(mission_profiles):
        if name not in bundled_profiles:
            result.warn(
                f"[PROFILE] '{name}' in mission_mysat1/hardware_profiles/ "
                f"but absent from srdb/hardware/. "
                f"Will fail on clean install without obsw-srdb package."
            )

    for name in sorted(bundled_profiles - mission_profiles):
        result.note(
            f"[PROFILE] '{name}' bundled but not in mission_mysat1 "
            f"(available for other missions  -  not an error)"
        )


# ──────────────────────────────────────────────────────────────────────────────
# Check 7: SRDB namespace linting
# Implements: SVF-DEV-154
# ──────────────────────────────────────────────────────────────────────────────

# Model OUT ports that exist in code but have no SRDB ParameterDefinition.
# Each entry needs a justification. New orphans not listed here are errors.
KNOWN_NAMESPACE_GAPS: dict[str, str] = {
    # Internal physics coupling  -  simulation bus signals, not TM observables.
    # These are written by the dynamics model and read by sensor models; they
    # carry truth physics and are intentionally absent from the SRDB.
    "aocs.mag.true_x":   "Internal dynamics→magnetometer coupling; not a TM parameter",
    "aocs.mag.true_y":   "Internal dynamics→magnetometer coupling; not a TM parameter",
    "aocs.mag.true_z":   "Internal dynamics→magnetometer coupling; not a TM parameter",
    # OBC model internal: TM sequence counter used to signal new TM packets
    # to the simulation, not an observable parameter.
    "obc.tm_output":     "Internal OBC TM packet sequence signal; not a TM parameter",
    # GPS SRDB baseline not yet written (no milestone assigned yet).
    "gps.position_x":    "GPS SRDB baseline not yet written",
    "gps.position_y":    "GPS SRDB baseline not yet written",
    "gps.position_z":    "GPS SRDB baseline not yet written",
    "gps.velocity_x":    "GPS SRDB baseline not yet written",
    "gps.velocity_y":    "GPS SRDB baseline not yet written",
    "gps.velocity_z":    "GPS SRDB baseline not yet written",
    "gps.fix":           "GPS SRDB baseline not yet written",
    "gps.altitude_km":   "GPS SRDB baseline not yet written",
    "gps.status":        "GPS SRDB baseline not yet written",
    # Thruster SRDB baseline not yet written.
    "aocs.thr1.thrust":      "Thruster SRDB baseline not yet written",
    "aocs.thr1.temperature": "Thruster SRDB baseline not yet written",
    "aocs.thr1.propellant":  "Thruster SRDB baseline not yet written",
    "aocs.thr1.status":      "Thruster SRDB baseline not yet written",
    # bdot controller internal outputs not yet in SRDB baseline.
    "aocs.bdot.bdot_x":  "bdot SRDB baseline not yet written",
    "aocs.bdot.bdot_y":  "bdot SRDB baseline not yet written",
    "aocs.bdot.bdot_z":  "bdot SRDB baseline not yet written",
    "aocs.bdot.active":  "bdot SRDB baseline not yet written",
    # Magnetorquer physical outputs: torques and power dissipation.
    # The SRDB defines commanded dipoles (TC) and status (TM), but not the
    # computed torques (internal physics) or power draw.
    "aocs.mtq.torque_x": "Internal physics output; add to SRDB when thruster model matures",
    "aocs.mtq.torque_y": "Internal physics output; add to SRDB when thruster model matures",
    "aocs.mtq.torque_z": "Internal physics output; add to SRDB when thruster model matures",
    "aocs.mtq.power_w":  "MTQ power dissipation TM; SRDB entry not yet written",
    # Thermal model publishes panel-level temperatures using model-internal
    # node IDs (panel_plus_x etc.). The SRDB thermal section uses physical
    # sensor locations (battery, OBC, solar panel, structure). These will be
    # reconciled when the thermal model is refactored to match sensor placement.
    "thermal.panel_plus_x.temp_degc":  "Thermal model uses model-internal node IDs; SRDB uses physical sensor locations",
    "thermal.panel_minus_x.temp_degc": "Thermal model uses model-internal node IDs; SRDB uses physical sensor locations",
    "thermal.internal.temp_degc":      "Thermal model uses model-internal node IDs; SRDB uses physical sensor locations",
    "thermal.cavity.temp_degc":        "Thermal cavity is a simulation aggregate; map to physical sensor in future milestone",
    "thermal.min_temp_degc":           "Aggregate telemetry; not yet in SRDB baseline",
    "thermal.max_temp_degc":           "Aggregate telemetry; not yet in SRDB baseline",
    # SBT temperature sensor not yet in TTC SRDB baseline.
    "ttc.sbt.temperature": "SBT temperature TM not yet in SRDB baseline",
}

# All model factories to instantiate for port extraction.
# Models that require a binary (FMU) at instantiation are excluded  -  they
# declare their ports without loading the FMU so all work with mocks.
# SRDB TM definitions that no model publishes yet, on purpose.
KNOWN_UNPUBLISHED_TM: dict[str, str] = {
    # Physical sensor locations. The thermal model exposes internal node IDs
    # (see the thermal.* entries in KNOWN_NAMESPACE_GAPS); mapping nodes to
    # these sensors is planned, so the definitions stay.
    "thermal.battery.temperature":     "Physical sensor; thermal node mapping planned",
    "thermal.heater.battery_status":   "Physical sensor; thermal node mapping planned",
    "thermal.obc.temperature":         "Physical sensor; thermal node mapping planned",
    "thermal.solar_panel.temperature": "Physical sensor; thermal node mapping planned",
    "thermal.structure.temperature":   "Physical sensor; thermal node mapping planned",
    # Battery IN port; mysat1 feeds it from eps.pcdu.charge_current via a
    # wiring override, so no model declares it as an OUT port.
    "eps.battery.charge_current":      "Battery input, wired from eps.pcdu.charge_current",
}


# Whole namespaces that are known gaps, matched by prefix.
KNOWN_NAMESPACE_GAP_PREFIXES: dict[str, str] = {
    # OrbitalEnvironment truth outputs (ECI state, geodetic position, eclipse,
    # sun vector, NED B-field) consumed by sensor models. Not SRDB-governed and
    # not domain.subsystem.parameter shaped; renaming is a separate task.
    "orbital.": "OrbitalEnvironment truth signal; not a TM parameter",
}


def _known_gap(port: str) -> str | None:
    if port in KNOWN_NAMESPACE_GAPS:
        return KNOWN_NAMESPACE_GAPS[port]
    for prefix, why in KNOWN_NAMESPACE_GAP_PREFIXES.items():
        if port.startswith(prefix):
            return why
    return None


_NAMESPACE_CHECK_MODELS: dict[str, tuple[str, str]] = {
    "magnetometer":    ("svf.models.aocs.magnetometer",   "make_magnetometer"),
    "magnetorquer":    ("svf.models.aocs.magnetorquer",   "make_magnetorquer"),
    "gyroscope":       ("svf.models.aocs.gyroscope",      "make_gyroscope"),
    "reaction_wheel":  ("svf.models.aocs.reaction_wheel", "make_reaction_wheel"),
    "star_tracker":    ("svf.models.aocs.star_tracker",   "make_star_tracker"),
    "css":             ("svf.models.aocs.css",             "make_css"),
    "gps":             ("svf.models.aocs.gps",             "make_gps"),
    "thruster":        ("svf.models.aocs.thruster",        "make_thruster"),
    "bdot_controller": ("svf.models.aocs.bdot_controller", "make_bdot_controller"),
    "dynamics":        ("svf.models.dynamics.kde_equipment", "make_kde_equipment"),
    "thermal":         ("svf.models.thermal.thermal",      "make_thermal"),
    "obc_thermal":     ("svf.models.dhs.obc_thermal",      "make_obc_thermal"),
    "pcdu":            ("svf.models.eps.pcdu",              "make_pcdu"),
    "battery":         ("svf.models.eps.battery",           "make_battery"),
    "solar_array":     ("svf.models.eps.solar_array",       "make_solar_array"),
    "sbt":             ("svf.models.ttc.sbt",               "make_sbt"),
    "rigid_body":      ("svf.models.dynamics.rigid_body",   "make_rigid_body_dynamics"),
    "orbital_env":     ("svf.tools.checkcons",              "_make_orbital_for_check"),
    "obc":             ("svf.tools.checkcons",              "_make_obc_for_check"),
}


def _make_obc_for_check(sync: Any, store: Any, cmd: Any) -> Any:
    """ObcEquipment needs an ObcConfig; adapt it to the (sync, store, cmd) factory shape."""
    from svf.models.dhs.obc import ObcConfig, ObcEquipment
    return ObcEquipment(ObcConfig(), sync, store, cmd)


def _make_orbital_for_check(sync: Any, store: Any, cmd: Any) -> Any:
    """OrbitalEnvironment needs a TLE; any valid one exposes the same ports."""
    from svf.models.environment.orbital_environment import make_orbital_environment
    return make_orbital_environment(
        sync, store, cmd,
        tle_line1="1 25544U 98067A   26001.50000000  .00002182  00000-0  40084-4 0  9995",
        tle_line2="2 25544  51.6416  87.8613 0006828  93.5613  23.7542 15.49499526431108",
    )


def check_srdb_namespace(svf_root: Path, result: CheckResult) -> None:
    """
    Verify that every OUT port declared by a NativeEquipment model factory
    has a corresponding ParameterDefinition in the SRDB baseline.

    OUT ports are telemetry outputs  -  they should always be governed by the
    SRDB. Missing definitions are flagged as errors unless listed in
    KNOWN_NAMESPACE_GAPS with a justification.

    Also reports SRDB TM parameters that no model OUT port writes (dead
    definitions) as warnings, since they may be obsolete.

    Implements: SVF-DEV-154
    """
    import importlib
    import sys as _sys

    svf_src = svf_root / "src"
    if str(svf_src) not in _sys.path:
        _sys.path.insert(0, str(svf_src))

    # Load SRDB baseline
    srdb_dir = svf_root / "srdb" / "baseline"
    if not srdb_dir.exists():
        result.warn("[SRDB-NS] srdb/baseline/ not found  -  skipping namespace check")
        return

    try:
        from svf.srdb.loader import SrdbLoader
        from svf.srdb.definitions import Classification
        loader = SrdbLoader()
        for f in sorted(srdb_dir.glob("*.yaml")):
            loader.load_baseline(f)
        srdb = loader.build()
    except Exception as e:
        result.warn(f"[SRDB-NS] Could not load SRDB: {e}  -  skipping namespace check")
        return

    srdb_names = set(srdb._parameters)
    srdb_tm_names = {
        name for name, defn in srdb._parameters.items()
        if defn.classification == Classification.TM
    }

    # Instantiate each model with mock infra and collect OUT port names
    try:
        from svf.core.abstractions import SyncProtocol
        from svf.stores.parameter_store import ParameterStore
        from svf.stores.command_store import CommandStore

        class _MockSync(SyncProtocol):
            def reset(self) -> None: pass
            def publish_ready(self, model_id: str, t: float) -> None: pass
            def wait_for_ready(self, expected: list, timeout: float) -> bool: return True

        mock_sync  = _MockSync()
        mock_store = ParameterStore()
        mock_cmd   = CommandStore()
    except Exception as e:
        result.warn(f"[SRDB-NS] Could not create mock infra: {e}  -  skipping namespace check")
        return

    all_model_out_ports: set[str] = set()
    n_orphan_errors   = 0
    n_orphan_known    = 0

    for model_name, (mod_path, factory_name) in _NAMESPACE_CHECK_MODELS.items():
        try:
            mod     = importlib.import_module(mod_path)
            factory = getattr(mod, factory_name)
            eq      = factory(mock_sync, mock_store, mock_cmd)
            out_ports = [p.name for p in eq.out_ports()]
            all_model_out_ports.update(out_ports)
        except Exception as e:
            result.warn(f"[SRDB-NS] Could not instantiate '{model_name}': {e}")
            continue

        for port in out_ports:
            if port in srdb_names:
                continue
            gap = _known_gap(port)
            if gap is not None:
                n_orphan_known += 1
                result.note(
                    f"[SRDB-NS] '{port}' (model: {model_name}): "
                    f"no SRDB definition  -  known gap: {gap}"
                )
            else:
                n_orphan_errors += 1
                result.error(
                    f"[SRDB-NS] '{port}' (model: {model_name}) is declared as "
                    f"an OUT port but has no ParameterDefinition in the SRDB. "
                    f"Add a definition in srdb/baseline/, or add to "
                    f"KNOWN_NAMESPACE_GAPS with a justification."
                )

    # Dead TM definitions: in SRDB as TM, but no model writes them
    dead_tm = srdb_tm_names - all_model_out_ports - KNOWN_UNPUBLISHED_TM.keys()
    for name in sorted(dead_tm):
        result.warn(
            f"[SRDB-NS] '{name}' is defined in SRDB as TM but no model "
            f"declares it as an OUT port. It may be obsolete or owned by an "
            f"external model (e.g. OBCEmulatorAdapter)."
        )

    result.note(
        f"[SRDB-NS] {len(all_model_out_ports)} total model OUT ports checked; "
        f"{n_orphan_errors} new orphans (errors), "
        f"{n_orphan_known} known gaps (notes), "
        f"{len(dead_tm)} dead TM definitions (warnings)."
    )


# ──────────────────────────────────────────────────────────────────────────────
# Check 8: S5 mode-event mapping
# Implements: SVF-DEV-216
# ──────────────────────────────────────────────────────────────────────────────

# openobsw mode-transition event name (srdb/data/events.yaml) -> (event ID,
# obc_mode the event announces). OBCEmulatorAdapter keys its mode hint on these
# IDs (S5_MODE_EVENTS in obc_emulator.py). An event that openobsw renumbers,
# renames or removes leaves the adapter keyed on an ID nothing emits, with no
# error anywhere: that was the state before SVF-DEV-216 (0x0003 mapped,
# 0x0004 and 0x0005 ignored). 0x0003 safe_mode_exit is not listed: openobsw
# removed it after v0.18, having never emitted it.
S5_MODE_EVENT_TABLE: dict[str, tuple[int, str]] = {
    "safe_mode_entry": (0x0002, "SAFE"),
    "standby_entry":   (0x0004, "STANDBY"),
    "nominal_entry":   (0x0005, "NOMINAL"),
}

# openobsw events named like this announce a mode transition. One that is not
# in S5_MODE_EVENT_TABLE is reported as a warning: the name is a heuristic.
_MODE_EVENT_NAME_RE = re.compile(r"_(entry|exit)$")

def _openobsw_srdb_yaml(
    obsw_root: Path,
    filename: str,
    tag: str,
    result: CheckResult,
) -> tuple[Any, str] | None:
    """
    Parse ``srdb/data/<filename>`` of openobsw; returns (content, source).

    ``obsw_root`` is an openobsw checkout or a gitingest ``.txt`` snapshot
    containing that file. Returns None, with a warning, when the file cannot
    be read, so a skipped comparison is never mistaken for a passed one.
    """
    import yaml

    if obsw_root.is_file():
        if obsw_root.suffix != ".txt":
            result.warn(
                f"[{tag}] --obsw points to a file that is not a .txt snapshot: "
                f"{obsw_root}  -  skipping the openobsw side"
            )
            return None
        section = re.compile(
            r"^={8,}\n(?:FILE|File):[ \t]*\S*srdb/data/" + re.escape(filename)
            + r"[ \t]*\n={8,}\n(.*?)(?=^={8,}\n(?:FILE|File):|\Z)",
            re.MULTILINE | re.DOTALL,
        )
        m = section.search(obsw_root.read_text(encoding="utf-8", errors="replace"))
        if m is None:
            result.warn(
                f"[{tag}] no srdb/data/{filename} section in snapshot "
                f"{obsw_root.name}  -  skipping the openobsw side"
            )
            return None
        text, source = m.group(1), f"{obsw_root.name} (srdb/data/{filename})"
    else:
        path = obsw_root / "srdb" / "data" / filename
        if not path.exists():
            result.warn(f"[{tag}] {path} not found  -  skipping the openobsw side")
            return None
        text, source = path.read_text(encoding="utf-8"), str(path)

    try:
        return yaml.safe_load(text), source
    except Exception as e:
        result.warn(
            f"[{tag}] could not parse {source}: {e}  -  skipping the openobsw side"
        )
        return None


def _adapter_s5_mode_events(emulator_py: Path) -> dict[int, str] | None:
    """
    Read ``S5_MODE_EVENTS`` from obc_emulator.py as {event ID: mode name}.

    Parsed from the source under the checked root, not imported, so the result
    describes that checkout even when another opensvf is installed. Returns
    None when the table is missing or is not a literal of the form
    ``{0x0002: MODE_SAFE, ...}``.
    """
    tree = ast.parse(emulator_py.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        else:
            continue
        if not (isinstance(target, ast.Name) and target.id == "S5_MODE_EVENTS"):
            continue
        if not isinstance(value, ast.Dict):
            return None
        table: dict[int, str] = {}
        for key, val in zip(value.keys, value.values):
            if not (isinstance(key, ast.Constant) and isinstance(key.value, int)
                    and isinstance(val, ast.Name) and val.id.startswith("MODE_")):
                return None
            table[key.value] = val.id.removeprefix("MODE_")
        return table
    return None


SIM_ONLY_EVENT_MIN = 0xF000


def _hex(value: int | None) -> str:
    return "nothing" if value is None else f"0x{value:04X}"


def _stub_events(obc_py: Path) -> tuple[dict[str, int], dict[str, int]] | None:
    """
    Read the OBC model's events from obc.py: (``OPENOBSW_EVENTS`` as
    {openobsw name: ID}, every module-level ``EVENT_* = <int>`` as {constant:
    ID}). Parsed from the source like ``_adapter_s5_mode_events``. Returns
    None when ``OPENOBSW_EVENTS`` is missing or not a {str: int} literal.
    """
    tree = ast.parse(obc_py.read_text(encoding="utf-8"))
    shared: dict[str, int] | None = None
    own: dict[str, int] = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        else:
            continue
        if not isinstance(target, ast.Name):
            continue
        if target.id == "OPENOBSW_EVENTS":
            if not isinstance(value, ast.Dict):
                return None
            shared = {}
            for key, val in zip(value.keys, value.values):
                if not (isinstance(key, ast.Constant) and isinstance(key.value, str)
                        and isinstance(val, ast.Constant) and isinstance(val.value, int)):
                    return None
                shared[key.value] = val.value
        elif (target.id.startswith("EVENT_") and isinstance(value, ast.Constant)
              and isinstance(value.value, int)):
            own[target.id] = value.value
    return None if shared is None else (shared, own)


def _openobsw_events(obsw_root: Path, result: CheckResult) -> dict[str, int] | None:
    """
    Read openobsw's event definitions (srdb/data/events.yaml) as {name: ID}.

    Returns None, with a warning, when the definitions cannot be read.
    """
    loaded = _openobsw_srdb_yaml(obsw_root, "events.yaml", "S5-MODE", result)
    if loaded is None:
        return None
    raw, source = loaded
    try:
        events = {str(e["name"]): int(e["id"]) for e in raw["events"]}
    except Exception as e:
        result.warn(
            f"[S5-MODE] could not read event definitions from {source}: {e}  -  "
            f"skipping the openobsw side"
        )
        return None
    result.note(f"[S5-MODE] {len(events)} openobsw events read from {source}")
    return events


def check_s5_mode_events(
    svf_root: Path,
    obsw_root: Path | None,
    result: CheckResult,
) -> None:
    """
    Verify the S5 mode-event mapping the OBC adapter uses.

    Python side (always): ``S5_MODE_EVENTS`` in obc_emulator.py maps exactly
    the IDs in ``S5_MODE_EVENT_TABLE`` to the same modes. Changing one without
    the other is an error, so the table here cannot go stale silently.

    openobsw side (with --obsw): every event in ``S5_MODE_EVENT_TABLE`` exists
    in openobsw's srdb/data/events.yaml under the same name and ID. A removed,
    renamed or renumbered mode event is an error. An openobsw event named
    ``*_entry`` or ``*_exit`` that the table does not list is a warning.

    The OBC model used in stub mode (obc.py) is checked the same way: its
    ``OPENOBSW_EVENTS`` must give the mode events the IDs of the table above,
    its own ``EVENT_*`` IDs must be in the simulator-only range 0xF000-0xFFFF,
    and, with --obsw, every ``OPENOBSW_EVENTS`` name must exist in openobsw
    with the same ID and no openobsw event may use one of its own IDs.

    Implements: SVF-DEV-216, SVF-DEV-229
    """
    emulator_py = svf_root / "src" / "svf" / "models" / "dhs" / "obc_emulator.py"
    if not emulator_py.exists():
        result.warn(
            f"[S5-MODE] {emulator_py.relative_to(svf_root)} not found  -  "
            f"skipping S5 mode-event check"
        )
        return

    adapter = _adapter_s5_mode_events(emulator_py)
    if adapter is None:
        result.error(
            "[S5-MODE] S5_MODE_EVENTS not found in obc_emulator.py as a literal "
            "{event ID: MODE_x} table. The adapter's S5 mode-event mapping "
            "cannot be checked against openobsw."
        )
        return

    expected = {eid: mode for eid, mode in S5_MODE_EVENT_TABLE.values()}
    names = {eid: name for name, (eid, _) in S5_MODE_EVENT_TABLE.items()}
    for eid in sorted(expected.keys() | adapter.keys()):
        want, have = expected.get(eid), adapter.get(eid)
        if want == have:
            continue
        if have is None:
            result.error(
                f"[S5-MODE] event 0x{eid:04X} ({names[eid]}) announces {want} "
                f"but S5_MODE_EVENTS in obc_emulator.py does not map it."
            )
        elif want is None:
            result.error(
                f"[S5-MODE] obc_emulator.py maps event 0x{eid:04X} to {have} "
                f"but S5_MODE_EVENT_TABLE has no such mode event. Add it here "
                f"with its openobsw name so it is checked against events.yaml."
            )
        else:
            result.error(
                f"[S5-MODE] event 0x{eid:04X} ({names[eid]}): obc_emulator.py "
                f"maps it to {have}, S5_MODE_EVENT_TABLE says {want}."
            )

    obc_py = emulator_py.with_name("obc.py")
    stub = _stub_events(obc_py) if obc_py.exists() else None
    if stub is None:
        result.error(
            "[S5-MODE] OPENOBSW_EVENTS not found in obc.py as a literal "
            "{openobsw name: ID} table. The stub's events cannot be checked."
        )
    else:
        shared, own = stub
        for name, (eid, _) in S5_MODE_EVENT_TABLE.items():
            if shared.get(name) != eid:
                result.error(
                    f"[S5-MODE] obc.py OPENOBSW_EVENTS gives '{name}' "
                    f"{_hex(shared.get(name))}, the adapter maps 0x{eid:04X}: "
                    f"stub and pipe mode would report the transition differently."
                )
        for const, eid in sorted(own.items()):
            if eid < SIM_ONLY_EVENT_MIN or eid > 0xFFFF:
                result.error(
                    f"[S5-MODE] obc.py {const} = 0x{eid:04X} is outside the "
                    f"simulator-only range 0xF000-0xFFFF, where it may collide "
                    f"with an openobsw event."
                )

    if obsw_root is None:
        result.note(
            "[S5-MODE] openobsw side skipped (pass --obsw to compare with "
            "srdb/data/events.yaml)"
        )
        return

    events = _openobsw_events(obsw_root, result)
    if events is None:
        return
    by_id = {eid: name for name, eid in events.items()}

    for name, (eid, mode) in S5_MODE_EVENT_TABLE.items():
        if name not in events:
            now = by_id.get(eid)
            result.error(
                f"[S5-MODE] openobsw no longer defines event '{name}', which "
                f"the adapter maps as 0x{eid:04X} -> {mode}"
                + (f"; 0x{eid:04X} is now '{now}'" if now else "")
                + ". Update S5_MODE_EVENTS in obc_emulator.py and "
                  "S5_MODE_EVENT_TABLE."
            )
        elif events[name] != eid:
            result.error(
                f"[S5-MODE] openobsw event '{name}' is 0x{events[name]:04X}, "
                f"but the adapter maps 0x{eid:04X} -> {mode}. Renumbered in "
                f"openobsw without updating SVF?"
            )

    for name, eid in sorted(events.items(), key=lambda kv: kv[1]):
        if _MODE_EVENT_NAME_RE.search(name) and name not in S5_MODE_EVENT_TABLE:
            result.warn(
                f"[S5-MODE] openobsw event '{name}' (0x{eid:04X}) looks like a "
                f"mode transition but is not in S5_MODE_EVENT_TABLE; the "
                f"adapter takes no mode hint from it."
            )

    if stub is not None:
        shared, own = stub
        for name, eid in shared.items():
            if events.get(name) != eid:
                result.error(
                    f"[S5-MODE] obc.py reports '{name}' as 0x{eid:04X}; openobsw "
                    + (f"defines it as 0x{events[name]:04X}" if name in events
                       else "does not define it")
                    + ". Update OPENOBSW_EVENTS in obc.py."
                )
        for const, eid in sorted(own.items()):
            if eid in by_id:
                result.error(
                    f"[S5-MODE] obc.py {const} = 0x{eid:04X} is openobsw's "
                    f"'{by_id[eid]}': a stub-only event must not share its ID."
                )

    result.note(
        f"[S5-MODE] {len(S5_MODE_EVENT_TABLE)} mode events"
        + (f" and {len(stub[0])} stub events" if stub is not None else "")
        + " compared with openobsw"
    )


# ──────────────────────────────────────────────────────────────────────────────
# Check 9: Housekeeping set layouts
# Implements: SVF-DEV-217
# ──────────────────────────────────────────────────────────────────────────────

def _fmt_sizes(sizes: Any) -> str:
    return "{" + ", ".join(str(n) for n in sizes) + "}"


def check_hk_set_layouts(
    svf_root: Path,
    obsw_root: Path | None,
    result: CheckResult,
) -> None:
    """
    Verify the TM(3,25) housekeeping set layouts OBCEmulatorAdapter decodes with.

    Python side (always): src/svf/data/srdb/hk_sets.yaml loads through
    SrdbLoader, and every key is ``dhs.obc.<openobsw parameter name>``.

    openobsw side (with --obsw): the same sets exist in openobsw's
    srdb/data/hk_sets.yaml with the same ID, name and parameter order, and
    each parameter has the type openobsw's parameters.yaml gives it, hence
    the byte sizes openobsw binds (SRDB_HK_<SET>_SIZES). Any difference is an
    error: the adapter would decode shifted or mis-typed values without one.

    Implements: SVF-DEV-217
    """
    import sys as _sys

    svf_src = svf_root / "src"
    if str(svf_src) not in _sys.path:
        _sys.path.insert(0, str(svf_src))

    hk_yaml = svf_root / "src" / "svf" / "data" / "srdb" / "hk_sets.yaml"
    if not hk_yaml.exists():
        result.error(
            f"[HK-SETS] {hk_yaml.relative_to(svf_root)} not found. "
            f"OBCEmulatorAdapter has no housekeeping set layouts to decode with."
        )
        return
    try:
        from svf.srdb.loader import SrdbLoader
        svf_sets = SrdbLoader().load_hk_sets(hk_yaml)
    except Exception as e:
        result.error(f"[HK-SETS] could not load {hk_yaml.relative_to(svf_root)}: {e}")
        return

    for set_id, hk_set in sorted(svf_sets.items()):
        for param in hk_set.parameters:
            if param.name != f"dhs.obc.{param.obsw_name}":
                result.error(
                    f"[HK-SETS] set {set_id} ({hk_set.name}): key '{param.name}' "
                    f"for openobsw parameter '{param.obsw_name}' is not "
                    f"'dhs.obc.{param.obsw_name}'."
                )
    result.note(
        f"[HK-SETS] {len(svf_sets)} housekeeping sets loaded from "
        f"{hk_yaml.relative_to(svf_root)}"
    )

    if obsw_root is None:
        result.note(
            "[HK-SETS] openobsw side skipped (pass --obsw to compare with "
            "srdb/data/hk_sets.yaml and parameters.yaml)"
        )
        return

    loaded_sets = _openobsw_srdb_yaml(obsw_root, "hk_sets.yaml", "HK-SETS", result)
    loaded_params = _openobsw_srdb_yaml(obsw_root, "parameters.yaml", "HK-SETS", result)
    if loaded_sets is None or loaded_params is None:
        return
    try:
        obsw_types = {str(p["name"]): str(p["type"])
                      for p in loaded_params[0]["parameters"]}
        obsw_sets = {int(h["id"]): (str(h["name"]), [str(n) for n in h["parameters"]])
                     for h in loaded_sets[0]["hk_sets"]}
    except Exception as e:
        result.warn(
            f"[HK-SETS] could not read openobsw housekeeping sets: {e}  -  "
            f"skipping the openobsw side"
        )
        return

    from svf.srdb.definitions import HkWireType

    for set_id in sorted(obsw_sets.keys() - svf_sets.keys()):
        result.error(
            f"[HK-SETS] openobsw defines set {set_id} ({obsw_sets[set_id][0]}) "
            f"but hk_sets.yaml does not. Its reports would not be decoded."
        )
    for set_id in sorted(svf_sets.keys() - obsw_sets.keys()):
        result.error(
            f"[HK-SETS] hk_sets.yaml defines set {set_id} "
            f"({svf_sets[set_id].name}) but openobsw does not."
        )

    for set_id in sorted(svf_sets.keys() & obsw_sets.keys()):
        hk_set = svf_sets[set_id]
        obsw_name, obsw_params = obsw_sets[set_id]
        if hk_set.name != obsw_name:
            result.error(
                f"[HK-SETS] set {set_id} is '{hk_set.name}' in hk_sets.yaml "
                f"and '{obsw_name}' in openobsw."
            )
        svf_params = [p.obsw_name for p in hk_set.parameters]
        if svf_params != obsw_params:
            result.error(
                f"[HK-SETS] set {set_id} ({obsw_name}) parameters differ. "
                f"openobsw: {obsw_params}; hk_sets.yaml: {svf_params}."
            )
            continue
        obsw_sizes: list[int] = []
        for param in hk_set.parameters:
            obsw_type = obsw_types.get(param.obsw_name)
            if obsw_type is None:
                result.error(
                    f"[HK-SETS] set {set_id} ({obsw_name}): openobsw "
                    f"parameters.yaml has no parameter '{param.obsw_name}'."
                )
                continue
            if obsw_type != param.wire_type.value:
                result.error(
                    f"[HK-SETS] set {set_id} ({obsw_name}): '{param.obsw_name}' "
                    f"is {obsw_type} in openobsw and {param.wire_type.value} "
                    f"in hk_sets.yaml."
                )
            try:
                obsw_sizes.append(HkWireType(obsw_type).size)
            except ValueError:
                result.error(
                    f"[HK-SETS] set {set_id} ({obsw_name}): openobsw type "
                    f"'{obsw_type}' of '{param.obsw_name}' is not one "
                    f"opensvf can decode."
                )
        if len(obsw_sizes) == len(hk_set.sizes) and tuple(obsw_sizes) != hk_set.sizes:
            result.error(
                f"[HK-SETS] set {set_id} ({obsw_name}): openobsw binds sizes "
                f"{_fmt_sizes(obsw_sizes)} (SRDB_HK_{obsw_name.upper()}_SIZES), "
                f"hk_sets.yaml gives {_fmt_sizes(hk_set.sizes)}."
            )

    result.note(
        f"[HK-SETS] {len(svf_sets.keys() & obsw_sets.keys())} housekeeping sets "
        f"compared with openobsw"
    )


# ──────────────────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────────────────

# ──────────────────────────────────────────────────────────────────────────────
# Check 10: Compatibility pin
# ──────────────────────────────────────────────────────────────────────────────

_PIN_RE = re.compile(r"^v\d+\.\d+(\.\d+)?$")

# docs/compatibility.yaml row for main between releases (SVF-DEV-237)
UNRELEASED = "unreleased"


def current_compatibility(svf_root: Path) -> dict[str, Any]:
    """
    What this checkout is compatible with, read from the sources: the
    pyproject version, the openobsw pin, and the wire protocol versions and
    sensor frame size of OBCEmulatorAdapter. tools/gen_docs.py builds the
    compatibility page from the same values.
    """
    import sys as _sys

    svf_src = svf_root / "src"
    if str(svf_src) not in _sys.path:
        _sys.path.insert(0, str(svf_src))
    from svf.models.dhs import obc_emulator

    version = re.search(r'^version\s*=\s*"([^"]+)"',
                        (svf_root / "pyproject.toml").read_text(), re.M)
    return {
        "opensvf": version.group(1) if version else "",
        "openobsw": (svf_root / ".openobsw-version").read_text().strip(),
        "wire_protocol": list(obc_emulator.SUPPORTED_WIRE_PROTOCOLS),
        "sensor_frame_bytes": obc_emulator._SENSOR_LEN,
    }


def wire_protocol_versions(value: Any) -> list[int]:
    """``wire_protocol`` of a compatibility.yaml row: one version or a list."""
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


def wire_protocol_label(value: Any) -> str:
    """``4`` as "v4", ``[4, 5]`` as "v4, v5", no value as ""."""
    return ", ".join(f"v{v}" for v in wire_protocol_versions(value))


def compatibility_mismatches(svf_root: Path, cur: dict[str, Any]) -> list[str]:
    """
    Where docs/compatibility.yaml and the README compatibility table
    disagree with ``cur`` (from current_compatibility). Empty when they agree.

    The pin is checked against the ``unreleased`` row when there is one (the
    openobsw pin moved since the last release), else against the row for the
    pyproject version.
    """
    import yaml

    out: list[str] = []
    if not cur["opensvf"]:
        out.append("pyproject.toml has no version")
    if not _PIN_RE.match(cur["openobsw"]):
        out.append(f".openobsw-version is {cur['openobsw']!r}, not a release tag "
                   f"like v0.20")

    hist = svf_root / "docs" / "compatibility.yaml"
    releases = (yaml.safe_load(hist.read_text()) or {}).get("releases", []) \
        if hist.exists() else []
    rows = [r for r in releases if str(r.get("opensvf")) == cur["opensvf"]]
    unreleased = [r for r in releases if str(r.get("opensvf")) == UNRELEASED]
    if not rows:
        out.append(f"docs/compatibility.yaml has no row for opensvf {cur['opensvf']}")
    # Between releases the pin can move: the "unreleased" row then describes
    # this checkout, and the release PR renames it to the new version.
    target = unreleased[0] if unreleased else (rows[0] if rows else None)
    if unreleased and releases[0] is not unreleased[0]:
        out.append(f"docs/compatibility.yaml: the {UNRELEASED!r} row must be the first")
    if target is not None:
        label = UNRELEASED if unreleased else cur["opensvf"]
        for key in ("openobsw", "wire_protocol", "sensor_frame_bytes"):
            found, wanted = target.get(key), cur[key]
            if key == "wire_protocol":
                found, wanted = wire_protocol_versions(found), wire_protocol_versions(wanted)
            if found != wanted:
                out.append(
                    f"docs/compatibility.yaml opensvf {label}: {key} is "
                    f"{found!r}, the code says {wanted!r}")

    readme = (svf_root / "README.md").read_text(encoding="utf-8")
    m = re.search(r"^\| openobsw \| (\S+) .*wire protocol (v\d+(?:, v\d+)*)", readme, re.M)
    if m is None:
        out.append("README.md compatibility table has no openobsw row")
    else:
        if m.group(1) != cur["openobsw"]:
            out.append(f"README.md compatibility table names openobsw "
                       f"{m.group(1)}, .openobsw-version is {cur['openobsw']}")
        spoken = wire_protocol_label(cur["wire_protocol"])
        if m.group(2) != spoken:
            out.append(f"README.md compatibility table names wire protocol "
                       f"{m.group(2)}, the adapter speaks {spoken}")
    m = re.search(r"^\| opensvf \| v?(\S+) ", readme, re.M)
    if m is None or m.group(1) != cur["opensvf"]:
        found = m.group(1) if m else "no row"
        out.append(f"README.md compatibility table names opensvf {found}, "
                   f"pyproject.toml says {cur['opensvf']}")
    return out


def _obsw_tag(obsw_root: Path) -> str | None:
    """The release tag checked out at obsw_root, or None (not a tag or not git)."""
    import subprocess

    try:
        out = subprocess.run(
            ["git", "-C", str(obsw_root), "describe", "--tags", "--exact-match"],
            capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def check_compatibility_pin(
    svf_root: Path,
    obsw_root: Path | None,
    result: CheckResult,
) -> None:
    """
    Verify that the compatibility page source (docs/compatibility.yaml) and
    the README compatibility table agree with the openobsw pin, the version
    and the wire protocol in the code. With --obsw on a git checkout, warn
    when it is not at the pinned tag: checks 3, 8 and 9 then compare against
    another openobsw than the one this version is tested with.

    Implements: SVF-DEV-221
    """
    cur = current_compatibility(svf_root)
    for msg in compatibility_mismatches(svf_root, cur):
        result.error(f"[COMPAT] {msg}")
    if obsw_root is not None and obsw_root.is_dir():
        tag = _obsw_tag(obsw_root)
        if tag != cur["openobsw"]:
            at = f"tag {tag}" if tag else "no release tag"
            result.warn(
                f"[COMPAT] --obsw is at {at}, the pin is {cur['openobsw']}: "
                f"checks 3, 8 and 9 compared against that checkout.")



# ──────────────────────────────────────────────────────────────────────────────
# Check 11: SRDB PUS parameter IDs against openobsw
# Implements: SVF-DEV-233
# ──────────────────────────────────────────────────────────────────────────────

def _srdb_pus_ids(svf_root: Path, result: CheckResult) -> dict[str, tuple[int, str | None]] | None:
    """{SRDB name: (PUS parameter ID, openobsw name or None)} from srdb/baseline."""
    import sys as _sys

    svf_src = svf_root / "src"
    if str(svf_src) not in _sys.path:
        _sys.path.insert(0, str(svf_src))
    srdb_dir = svf_root / "srdb" / "baseline"
    try:
        from svf.srdb.loader import SrdbLoader
        loader = SrdbLoader()
        for f in sorted(srdb_dir.glob("*.yaml")):
            loader.load_baseline(f)
        srdb = loader.build()
    except Exception as e:
        result.error(f"[PUS-ID] could not load the SRDB from {srdb_dir}: {e}")
        return None
    return {name: (d.pus.parameter_id, d.pus.obsw)
            for name, d in srdb._parameters.items() if d.pus is not None}


def check_pus_parameter_ids(
    svf_root: Path,
    obsw_root: Path | None,
    result: CheckResult,
) -> None:
    """
    Verify the PUS parameter IDs in the SRDB baseline against openobsw.

    Python side (always): no two SRDB parameters share a parameter ID.

    openobsw side (with --obsw): a parameter that names its openobsw
    counterpart (``pus.obsw``) has that parameter's ID in openobsw's
    srdb/data/parameters.yaml; any other parameter uses an ID openobsw does not
    define. A TC(20,1) built from the SRDB would otherwise set a different
    flight software parameter: before SVF-DEV-233 the b-dot dipole limit was
    0x20A1, openobsw's adcs_kp.

    Implements: SVF-DEV-233
    """
    ids = _srdb_pus_ids(svf_root, result)
    if ids is None:
        return

    by_id: dict[int, list[str]] = {}
    for name, (pid, _) in ids.items():
        by_id.setdefault(pid, []).append(name)
    for pid, names in sorted(by_id.items()):
        if len(names) > 1:
            result.error(
                f"[PUS-ID] parameter ID 0x{pid:04X} is used by {', '.join(sorted(names))}"
            )

    if obsw_root is None:
        result.note(
            "[PUS-ID] openobsw side skipped (pass --obsw to compare with "
            "srdb/data/parameters.yaml)"
        )
        return

    loaded = _openobsw_srdb_yaml(obsw_root, "parameters.yaml", "PUS-ID", result)
    if loaded is None:
        return
    raw, source = loaded
    try:
        obsw = {str(p["name"]): int(p["id"]) for p in raw["parameters"]}
    except Exception as e:
        result.warn(
            f"[PUS-ID] could not read parameter definitions from {source}: {e}  -  "
            f"skipping the openobsw side"
        )
        return
    obsw_by_id = {pid: name for name, pid in obsw.items()}

    for name, (pid, obsw_name) in sorted(ids.items()):
        if obsw_name is not None:
            if obsw_name not in obsw:
                result.error(
                    f"[PUS-ID] {name} names openobsw parameter '{obsw_name}', "
                    f"which openobsw does not define"
                    + (f"; 0x{pid:04X} is '{obsw_by_id[pid]}'" if pid in obsw_by_id else "")
                    + "."
                )
            elif obsw[obsw_name] != pid:
                result.error(
                    f"[PUS-ID] {name} is openobsw's '{obsw_name}', which is "
                    f"0x{obsw[obsw_name]:04X}, but the SRDB gives it 0x{pid:04X}."
                )
        elif pid in obsw_by_id:
            result.error(
                f"[PUS-ID] {name} uses 0x{pid:04X}, openobsw's "
                f"'{obsw_by_id[pid]}': a TC(20,1) for it would set that parameter "
                f"in the flight software. Give it a free ID, or 'obsw: "
                f"{obsw_by_id[pid]}' if it is that parameter."
            )

    named = sum(1 for _, o in ids.values() if o is not None)
    result.note(
        f"[PUS-ID] {len(ids)} SRDB parameter IDs compared with {len(obsw)} openobsw "
        f"parameters ({named} named as openobsw parameters)"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="SRDB cross-repository consistency checker for opensvf"
    )
    parser.add_argument(
        "--obsw",
        default=None,
        help=(
            "Path to openobsw repo root OR a gitingest .txt snapshot. "
            "In single-workspace environments (Firebase IDX, Codespaces) "
            "pass the gitingest snapshot directly: "
            "--obsw lipofefeyt-openobsw-*.txt"
        ),
    )
    parser.add_argument(
        "--svf",
        default=".",
        help="Path to opensvf repo root (default: current directory)",
    )
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()

    svf_root = Path(args.svf).resolve()
    if not (svf_root / "src" / "svf").exists():
        print(
            f"ERROR: opensvf src/svf not found under {svf_root}. "
            f"Run from the opensvf repo root or pass --svf.",
            file=sys.stderr,
        )
        return 2

    result = CheckResult()

    print(f"opensvf root: {svf_root}")
    if args.obsw:
        obsw_label = "snapshot" if Path(args.obsw).suffix == ".txt" else "root"
        print(f"openobsw {obsw_label}: {Path(args.obsw).resolve()}")
    print()

    print("  [1/11] Struct sizes...")
    check_struct_sizes(result)

    print("  [2/11] Python-side wire protocol mapping vs. obc_emulator.py...")
    check_wire_protocol_python_side(svf_root, result)

    if args.obsw:
        print("  [3/11] C struct field names vs. mapping table...")
        check_wire_protocol_c_side(Path(args.obsw).resolve(), result)
    else:
        print("  [3/11] C struct check skipped (pass --obsw <repo-or-txt> to enable)")
        result.note(
            "[WIRE/C] Skipped. In single-workspace environments (Firebase IDX, "
            "Codespaces) pass a gitingest snapshot: "
            "--obsw path/to/lipofefeyt-openobsw-*.txt"
        )

    print("  [4/11] Sensor producer/consumer symmetry...")
    check_sensor_producer_consumer_symmetry(svf_root, result)

    print("  [5/11] Requirement orphan detection...")
    check_requirement_orphans(svf_root, result)

    print("  [6/11] Hardware profile symmetry...")
    check_hardware_profile_symmetry(svf_root, result)

    print("  [7/11] SRDB namespace linting...")
    check_srdb_namespace(svf_root, result)

    obsw_root = Path(args.obsw).resolve() if args.obsw else None

    print("  [8/11] S5 mode-event mapping...")
    check_s5_mode_events(svf_root, obsw_root, result)

    print("  [9/11] Housekeeping set layouts...")
    check_hk_set_layouts(svf_root, obsw_root, result)

    print("  [10/11] Compatibility pin and docs...")
    check_compatibility_pin(svf_root, obsw_root, result)

    print("  [11/11] SRDB PUS parameter IDs...")
    check_pus_parameter_ids(svf_root, obsw_root, result)

    print()
    result.print_report(verbose=args.verbose)
    return 0 if result.ok() else 1


if __name__ == "__main__":
    sys.exit(main())