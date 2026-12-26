"""
OBC Emulator Adapter
Drop-in replacement for ObcStub using the openobsw host sim (obsw_sim).

Extended pipe protocol with type-prefixed frames:
  Type 0x01  -  TC uplink:       [0x01][uint16 BE length][PUS-C TC space packet]
  Type 0x02  -  Sensor injection: [0x02][uint16 BE length][obsw_sensor_frame_t]

obsw_sensor_frame_t (wire protocol v4 and v5, packed, little-endian):
  float mag_x, mag_y, mag_z; uint8_t mag_valid;
  float st_q_w, st_q_x, st_q_y, st_q_z; uint8_t st_valid;
  float gyro_x, gyro_y, gyro_z; uint8_t gyro_valid;
  float sim_time;
  int16_t obc_temperature_raw; uint8_t thermal_valid;

obsw_sim stdout (unchanged):
  [uint16 BE length][TM packet bytes] ... [0xFF sync]

Implements: SVF-DEV-029, SVF-DEV-034, SVF-DEV-037, SVF-DEV-169, SVF-DEV-217,
            SVF-DEV-219, SVF-DEV-238
"""

from __future__ import annotations

import logging
import math
import queue
import re
import socket
import struct
import subprocess
import importlib.metadata
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Mapping, Optional, Union

try:
    import serial as _pyserial
    _HAS_PYSERIAL = True
except ImportError:
    _pyserial = None
    _HAS_PYSERIAL = False

from svf.core.abstractions import SyncProtocol
from svf.stores.command_store import CommandStore
from svf.core.equipment import PortDefinition, PortDirection
from svf.models.dhs.hil_adapter import HilAdapter
from svf.models.dhs.obc import MODE_NOMINAL, MODE_SAFE, MODE_STANDBY
from svf.models.dhs.link_health import LinkHealth

# openobsw TM(1,2)/TM(1,8) failure codes. PUS leaves these to the mission;
# values from openobsw v0.16+ (SVF-DEV-209).
S1_FAILURE_CODES: dict[int, str] = {
    0x0002: "unknown service",
    0x0003: "unknown subtype",
    0x0004: "execution error",
    0x0005: "bad data",
    0x0006: "memory address",
    0x0007: "not allowed in this mode",
    0x0008: "busy: TC queue full",
}

# openobsw S8 function IDs (obsw/pus/s8.h) used for mode commands.
_S8_FN_RECOVER_NOMINAL = 1
_S8_FN_REQUEST_SAFE    = 2
_S8_FN_REQUEST_STANDBY = 3
_S8_MODE_FUNCTION: dict[int, int] = {
    MODE_NOMINAL: _S8_FN_RECOVER_NOMINAL,
    MODE_SAFE:    _S8_FN_REQUEST_SAFE,
    MODE_STANDBY: _S8_FN_REQUEST_STANDBY,
}

# openobsw mode-transition events (srdb/data/events.yaml) and the obc_mode each
# one announces. A hint between housekeeping reports only: HK set 3 carries the
# mode the flight software is in and overrides it (SVF-DEV-210, SVF-DEV-216).
# checkcons check [8/9] compares this table with openobsw's events.yaml.
# 0x0003 was safe_mode_exit: no target ever emitted it and openobsw removed it;
# leaving SAFE is announced by the entry event of the mode that follows.
S5_MODE_EVENTS: dict[int, int] = {
    0x0002: MODE_SAFE,       # safe_mode_entry
    0x0004: MODE_STANDBY,    # standby_entry
    0x0005: MODE_NOMINAL,    # nominal_entry
}
from svf.stores.parameter_store import ParameterStore
from svf.pus.tc import PusTcBuilder, PusTcPacket
from svf.pus.tm import PusTmPacket, PusTmParser
from svf.pus.services import PusService9
from svf.srdb.definitions import HkSetDefinition
from svf.srdb.loader import load_bundled_hk_sets

logger = logging.getLogger(__name__)

SYNC_BYTE = 0xFF

_APP_DATA_OFFSET = 17          # bytes: 6 primary + 11 secondary header
_DHS_OBC_HK_SID = 3
# DHS OBC HK (set 3) parameters the adapter mirrors into its own state and
# OUT ports, by openobsw name. Where they sit in the report comes from the
# SRDB housekeeping set layout, like every other set.
_DHS_OBC_HK_STATE = (
    "obc_mode", "obc_obt", "obc_watchdog_status", "obc_memory_used_pct",
    "obc_health", "obc_reset_count", "obc_cpu_load",
)
MAX_DESYNC = 3

# Serial reader: wait between empty non-blocking reads (SVF-DEV-235).
_SERIAL_IDLE_S = 0.001
# obsw_sim stderr lines kept for the report when the sim exits
STDERR_TAIL_LINES = 20

# openobsw FreeRTOS TMTC task queue depth (TC_QUEUE_DEPTH in src/task/tmtc.c).
# A TC that arrives while the queue is full is not run: the OBSW answers it
# with TM(1,2) code 0x0008 (openobsw#152). Before that fix it was lost silently.
_FREERTOS_TC_QUEUE_DEPTH = 4


def _detect_qemu_prefix(sim_path: Path) -> list[str]:
    """
    Auto-detect if sim_path needs QEMU to run on this host.
    Returns [] for native binaries, ['qemu-aarch64', '-L', glibc] for aarch64.
    """
    import shutil
    import subprocess

    try:
        result = subprocess.run(
            ["file", str(sim_path)],
            capture_output=True, text=True, timeout=5
        )
        output = result.stdout
    except Exception:
        return []

    if "ARM aarch64" in output:
        qemu = shutil.which("qemu-aarch64")
        if not qemu:
            raise RuntimeError(
                f"aarch64 binary detected but qemu-aarch64 not found. "
                f"Install with: nix-env -iA nixpkgs.qemu"
            )
        import os
        glibc = os.environ.get("AARCH64_GLIBC", "")
        if not glibc:
            import re
            match = re.search(r"interpreter (/nix/store/[^/]+)", output)
            if match:
                glibc = str(Path(match.group(1)).parent.parent)
        if not glibc:
            raise RuntimeError(
                "aarch64 glibc not found. Set AARCH64_GLIBC environment variable."
            )
        logger.info(f"[obc-emu] aarch64 binary detected  -  using QEMU: {qemu}")
        return [qemu, "-L", glibc]

    return []


FRAME_TC = 0x01
FRAME_SENSOR = 0x02
FRAME_ACTUATOR = 0x03
FRAME_TM = 0x04

# Wire protocol versions this adapter speaks, oldest first (SVF-DEV-238). They
# differ only in the actuator frame: v5 (openobsw#182) appends the thruster
# force to the v4 frame (openobsw v0.19 and later).
SUPPORTED_WIRE_PROTOCOLS = (4, 5)
_BANNER_RE = re.compile(r"wire protocol v(\d+)")

# obsw_sensor_frame_t: 3f+B + 4f+B + 3f+B + f + h+B = 50 bytes (little-endian, packed)
# obsw_actuator_frame_t (little-endian, packed):
#   v4: 3f + 3f + B + f      = 29 bytes
#   v5: 3f + 3f + B + f + 3f = 41 bytes
_SENSOR_FMT = "<3fB4fB3fBfhB"
_SENSOR_LEN = struct.calcsize(_SENSOR_FMT)
_ACTUATOR_FMT = "<6fBf"
_ACTUATOR_LEN = struct.calcsize(_ACTUATOR_FMT)
_ACTUATOR_V5_FMT = _ACTUATOR_FMT + "3f"
_ACTUATOR_V5_LEN = struct.calcsize(_ACTUATOR_V5_FMT)
_INT16_MIN, _INT16_MAX = -32768, 32767


def _supported_wire_protocols() -> str:
    return "wire protocol " + " or ".join(f"v{v}" for v in SUPPORTED_WIRE_PROTOCOLS)


class OBCEmulatorAdapter(HilAdapter):
    """
    Drop-in replacement for ``ObcStub`` using a real openobsw binary.

    Connects to ``obsw_sim`` (or a Renode ZynqMP emulation) and drives it
    through the SVF wire protocol, v4 or v5. Each simulation tick:

    1. Packs sensor values from ``ParameterStore`` into ``obsw_sensor_frame_t``
       and sends it as a type-0x02 frame.
    2. Sends the queued TCs as type-0x01 frames; none when nothing is queued.
    3. Reads response frames until the 0xFF sync byte, parsing TM packets and
       actuator commands.
    4. Injects actuator values into ``CommandStore`` for downstream equipment.

    **Transport modes:**

    - *Pipe mode* (default): spawns ``obsw_sim`` as a subprocess and
      communicates via ``stdin``/``stdout``.
    - *Socket mode*: connects to a Renode UART terminal over TCP. Set
      ``socket_addr=(host, port)`` and leave ``sim_path=None``.

    **aarch64 support:** If ``sim_path`` points to an AArch64 binary, QEMU
    user-mode emulation is detected automatically and applied transparently.

    **TM parsing:** openobsw TM packets carry no Packet Error Control field,
    so parsing defaults to ``tm_pec=False``. Pass ``tm_pec=True`` for a
    flight software that appends a CRC-16 to every TM packet.

    Implements: SVF-DEV-029, SVF-DEV-034, SVF-DEV-037, SVF-DEV-205, SVF-DEV-208,
                SVF-DEV-219, SVF-DEV-238
    """

    def __init__(
        self,
        sim_path: Optional[str | Path],
        sync_protocol: SyncProtocol,
        store: ParameterStore,
        command_store: Optional[CommandStore] = None,
        sync_timeout: float = 5.0,
        qemu_prefix: Optional[list[str]] = None,
        socket_addr: Optional[tuple[str, int]] = None,
        serial_port: Optional[str] = None,
        baud_rate: int = 115200,
        apid: int = 0x010,
        tm_pec: bool = False,
        hk_sets: Optional[Mapping[int, HkSetDefinition]] = None,
    ) -> None:
        self._sim_path = Path(sim_path) if sim_path is not None else None
        self._qemu_prefix = qemu_prefix or []
        self._socket_addr = socket_addr
        self._serial_port = serial_port
        self._baud_rate = baud_rate
        self._sock: Optional[socket.socket] = None
        self._serial_dev: Optional[Any] = None
        self._sync_timeout = sync_timeout
        self._apid = apid
        self._tc_seq = 0

        self._obt:    float = 0.0
        self._mode:   int = MODE_SAFE
        self._tm_seq: int = 0
        self._yamcs_bridge: "Optional[Any]" = None  # set externally

        self._obc_watchdog_status: int = 0
        self._obc_memory_used_pct: int = 0
        self._obc_health:          int = 0
        self._obc_reset_count:     int = 0
        self._obc_cpu_load:        int = 0
        self._obc_obt:             Optional[int] = None  # from HK set 3

        # FreeRTOS diagnostic counters (parsed from stderr / UART console)
        self._freertos_stack_overflow_count: int = 0
        self._freertos_iwdg_reset_count:     int = 0

        self._tm_queue:   list[PusTmPacket] = []
        self._tm_lock     = threading.Lock()
        # TCs from other threads (procedures, YAMCS) wait here; only the
        # simulation thread talks to the binary (SVF-DEV-208).
        self._tc_queue:   list[bytes] = []
        self._link        = LinkHealth()
        # Version named by the start-up banner; None without one (socket and
        # serial modes never see it).
        self.wire_protocol: Optional[int] = None
        # Thruster force of the last actuator frame, body frame [N]; zero from
        # a v4 frame. Decoded only: opensvf#248 feeds it to the dynamics.
        self.thrust: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._tc_lock     = threading.Lock()
        # openobsw TM packets carry no Packet Error Control field.
        self._tm_pec      = tm_pec
        self._tm_parser   = PusTmParser(pec=tm_pec)
        # TM(3,25) set layouts from the SRDB; the bundled openobsw sets by default.
        self._hk_sets: Mapping[int, HkSetDefinition] = (
            dict(hk_sets) if hk_sets is not None else load_bundled_hk_sets())
        self._hk_unknown_sets: set[int] = set()
        dhs_obc_hk = self._hk_sets.get(_DHS_OBC_HK_SID)
        if dhs_obc_hk is None:
            logger.warning(
                f"[obc-emu] no SRDB layout for HK set {_DHS_OBC_HK_SID}: mode and "
                "OBT will not follow the flight software")
        else:
            reported = {p.obsw_name for p in dhs_obc_hk.parameters}
            missing = [n for n in _DHS_OBC_HK_STATE if n not in reported]
            if missing:
                raise ValueError(
                    f"SRDB HK set {_DHS_OBC_HK_SID} ({dhs_obc_hk.name}) lacks "
                    f"{missing}, which OBCEmulatorAdapter reports as OBC state")
        self._consecutive_desync: int = 0

        self._proc:   Optional[subprocess.Popen[bytes]] = None
        self._reader: Optional[threading.Thread] = None
        # Pipe mode: last obsw_sim stderr lines, reported when the sim exits
        self._stderr_tail: deque[str] = deque(maxlen=STDERR_TAIL_LINES)
        self._stderr_thread: Optional[threading.Thread] = None
        self._rx_q:   queue.Queue[Optional[bytes]] = queue.Queue()
        self._alive = False

        super().__init__(
            equipment_id="obc",
            sync_protocol=sync_protocol,
            store=store,
            command_store=command_store,
        )
        self._port_values["dhs.obc.mode_cmd"]     = -1.0
        self._port_values["dhs.obc.time_sync_cmd"] = -1.0

    # ------------------------------------------------------------------ #
    # Equipment interface                                                  #
    # ------------------------------------------------------------------ #

    def _declare_ports(self) -> list[PortDefinition]:
        return [
            PortDefinition("obc.tc_input",             PortDirection.IN),
            PortDefinition("dhs.obc.mode_cmd",         PortDirection.IN),
            PortDefinition("dhs.obc.watchdog_kick",    PortDirection.IN),
            PortDefinition("dhs.obc.memory_dump_cmd",  PortDirection.IN),
            PortDefinition("dhs.obc.time_sync_cmd",
                           PortDirection.IN, unit="s"),
            PortDefinition("dhs.obc.mode",             PortDirection.OUT),
            PortDefinition("dhs.obc.obt",
                           PortDirection.OUT, unit="s"),
            PortDefinition("dhs.obc.watchdog_status",  PortDirection.OUT),
            PortDefinition("dhs.obc.memory_used_pct",
                           PortDirection.OUT, unit="%"),
            PortDefinition("dhs.obc.health",           PortDirection.OUT),
            PortDefinition("dhs.obc.reset_count",      PortDirection.OUT),
            PortDefinition("dhs.obc.cpu_load",
                           PortDirection.OUT, unit="%"),
            PortDefinition("obc.tm_output",            PortDirection.OUT),
        ]

    def _check_srdb_version(self, srdb_version: str) -> None:
        """Compare obsw_sim SRDB version against installed obsw-srdb package."""
        try:
            pkg_version = importlib.metadata.version("obsw-srdb")
        except importlib.metadata.PackageNotFoundError:
            logger.warning(
                "[obc-emu] obsw-srdb package not installed  -  "
                "cannot verify SRDB version handshake"
            )
            return

        if srdb_version != pkg_version:
            logger.warning(
                f"[obc-emu] SRDB VERSION MISMATCH: "
                f"obsw_sim={srdb_version} vs opensvf={pkg_version}  -  "
                f"parameter names may be inconsistent"
            )
        else:
            logger.info(
                f"[obc-emu] SRDB version handshake OK: {srdb_version}"
            )

    def _stderr_reader(self) -> None:
        """
        Read obsw_sim stderr for the whole run (pipe mode).

        Keeps the last ``STDERR_TAIL_LINES`` lines for the exit report, logs
        ``FATAL`` lines at ERROR and the rest at DEBUG, and parses the SRDB
        version and FreeRTOS diagnostics. Reading also keeps the pipe from
        filling and blocking the sim.

        Implements: SVF-DEV-220
        """
        proc = self._proc
        if proc is None or proc.stderr is None:
            return
        while True:
            try:
                raw = proc.stderr.readline()
            except (OSError, ValueError):
                break
            if not raw:
                break
            line = raw.decode(errors="replace").rstrip()
            self._on_stderr_line(line)

    def _on_stderr_line(self, line: str) -> None:
        self._stderr_tail.append(line)
        if "FATAL" in line:
            logger.error(f"[obsw] {line}")
        else:
            logger.debug(f"[obsw] {line}")
        if "SRDB version:" in line:
            srdb_version = line.split("SRDB version:")[-1].strip()
            self._check_srdb_version(srdb_version)
        self._on_obsw_freertos_diagnostic(line)

    def _obsw_exited(self) -> Optional[int]:
        """Exit status of obsw_sim if it has exited (pipe mode), else None."""
        if self._proc is None:
            return None
        return self._proc.poll()

    def _stderr_report(self) -> str:
        """Last stderr lines, for an exception message."""
        if self._stderr_thread is not None and self._obsw_exited() is not None:
            # Let the reader take what the sim wrote before it exited.
            self._stderr_thread.join(timeout=0.5)
        self._link.obsw_stderr_tail = list(self._stderr_tail)
        if not self._stderr_tail:
            return "no stderr output"
        return "last stderr:\n  " + "\n  ".join(self._stderr_tail)

    def _on_obsw_freertos_diagnostic(self, line: str) -> None:
        """
        Detect FreeRTOS runtime fault messages in a console output line.

        Recognised patterns (from FreeRTOS hooks in openobsw):
          - Stack overflow: ``vApplicationStackOverflowHook`` or
            ``Stack overflow`` (case-insensitive)
          - IWDG reset:     ``IWDG reset`` or ``watchdog reset`` in the
            boot banner (case-insensitive)

        Increments SVF-internal ParameterStore counters:
          ``svf.obc.freertos.stack_overflow_count``
          ``svf.obc.freertos.iwdg_reset_count``

        Implements: SVF-DEV-179
        """
        lower = line.lower()
        if "stackoverflow" in lower or "stack overflow" in lower:
            self._freertos_stack_overflow_count += 1
            logger.critical(
                "[obc-emu][freertos] Stack overflow detected: %s", line.strip()
            )
            if self._store is not None:
                self._store.write(
                    name="svf.obc.freertos.stack_overflow_count",
                    value=float(self._freertos_stack_overflow_count),
                    t=self._obt,
                    model_id=self.equipment_id,
                )
        elif "iwdg reset" in lower or "watchdog reset" in lower:
            self._freertos_iwdg_reset_count += 1
            logger.error(
                "[obc-emu][freertos] IWDG/watchdog reset detected: %s", line.strip()
            )
            if self._store is not None:
                self._store.write(
                    name="svf.obc.freertos.iwdg_reset_count",
                    value=float(self._freertos_iwdg_reset_count),
                    t=self._obt,
                    model_id=self.equipment_id,
                )

    # ------------------------------------------------------------------ #
    # Serial reader (UART mode  -  MSP430, STM32H750)                       #
    # ------------------------------------------------------------------ #

    def _start_serial_reader(self) -> None:
        """Start background thread reading bytes from UART into _rx_q."""
        self._alive = True
        self._reader = threading.Thread(
            target=self._serial_reader_thread,
            name="obc-emulator-serial-reader",
            daemon=True,
        )
        self._reader.start()

    def _serial_reader_thread(self) -> None:
        """
        Move UART bytes into _rx_q until teardown.

        An empty read sleeps _SERIAL_IDLE_S: the port is opened non-blocking,
        and without it the thread spun at full CPU, holding the GIL, whenever
        the OBSW was quiet (SVF-DEV-235).
        """
        dev = self._serial_dev
        if dev is None:
            return
        try:
            while self._alive:
                try:
                    chunk = dev.read(4096)
                except Exception as e:
                    logger.debug(f"[obc-emu] serial read: {e}")
                    break
                if not chunk:
                    # The port is non-blocking (timeout=0): wait a little
                    # instead of spinning at full CPU between frames.
                    time.sleep(_SERIAL_IDLE_S)
                    continue
                for byte in chunk:
                    self._rx_q.put(bytes([byte]))
        finally:
            self._rx_q.put(None)
            logger.debug("[obc-emu] serial reader exited")

    # ------------------------------------------------------------------ #
    # Socket reader (Renode mode)                                          #
    # ------------------------------------------------------------------ #

    def _start_socket_reader(self) -> None:
        """Start background thread reading bytes from Renode socket into _rx_q."""
        self._alive = True
        self._reader = threading.Thread(
            target=self._socket_reader_thread,
            name="obc-emulator-socket-reader",
            daemon=True,
        )
        self._reader.start()

    def _socket_reader_thread(self) -> None:
        sock = self._sock
        if sock is None:
            return
        try:
            while self._alive:
                try:
                    chunk = sock.recv(4096)
                except Exception as e:
                    logger.debug(f"[obc-emu] socket recv: {e}")
                    break
                if not chunk:
                    break
                for byte in chunk:
                    self._rx_q.put(bytes([byte]))
        finally:
            self._rx_q.put(None)
            logger.debug("[obc-emu] socket reader exited")

    def initialise(self, start_time: float = 0.0) -> None:
        if self._serial_port is not None:
            # Serial mode  -  connect to hardware UART (MSP430, STM32H750)
            if not _HAS_PYSERIAL:
                raise ImportError(
                    "pyserial is required for UART transport. "
                    "Install with: pip install 'opensvf[uart]'"
                )
            self._serial_dev = _pyserial.Serial(
                port=self._serial_port,
                baudrate=self._baud_rate,
                timeout=0,  # non-blocking reads; reader thread polls
            )
            logger.info(
                f"[obc-emu] Serial mode: {self._serial_port} @ {self._baud_rate} baud"
            )
            self._start_serial_reader()
            return

        if self._socket_addr is not None:
            # Socket mode  -  connect to Renode UART TCP terminal
            self._sock = socket.create_connection(
                self._socket_addr, timeout=self._sync_timeout
            )
            self._sock.settimeout(None)
            logger.info(
                f"[obc-emu] Socket mode: connected to "
                f"{self._socket_addr[0]}:{self._socket_addr[1]}"
            )
            self._start_socket_reader()
            return

        # Auto-detect QEMU prefix if not explicitly set
        if not self._qemu_prefix and self._sim_path is not None:
            self._qemu_prefix = _detect_qemu_prefix(self._sim_path)

        if self._sim_path is None or not self._sim_path.exists():
            raise FileNotFoundError(
                f"obsw_sim not found at {self._sim_path}."
            )
        self._proc = subprocess.Popen(
            self._qemu_prefix + [str(self._sim_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._alive = True
        self._reader = threading.Thread(
            target=self._stdout_reader,
            name="obc-emulator-reader",
            daemon=True,
        )
        self._reader.start()
        logger.info(f"[obc-emu] obsw_sim PID={self._proc.pid}")

        # Read startup lines synchronously  -  version handshake
        import time as _time
        _time.sleep(0.1)
        import select as _select
        import os as _os
        startup = b""
        if self._proc.stderr:
            for _ in range(5):
                ready = _select.select([self._proc.stderr], [], [], 0.2)
                if not ready[0]:
                    break
                raw = _os.read(self._proc.stderr.fileno(), 256)
                if not raw:
                    break
                startup += raw
        lines = startup.decode(errors="replace").splitlines()
        for line in lines:
            self._on_stderr_line(line)
        try:
            self._check_wire_protocol(lines)
        except RuntimeError:
            self.teardown()
            raise
        # The rest of stderr is read for the whole run (SVF-DEV-220).
        self._stderr_thread = threading.Thread(
            target=self._stderr_reader,
            name="obc-emulator-stderr",
            daemon=True,
        )
        self._stderr_thread.start()

    def _check_wire_protocol(self, banner: list[str]) -> None:
        """
        Refuse an obsw_sim that speaks no wire protocol in
        SUPPORTED_WIRE_PROTOCOLS, and record the version it named.

        openobsw v0.19 and later print ``Host sim started (wire protocol v4).``
        Older binaries print another protocol (v0.18: ``type-frame protocol
        v2``) and expect a 47-byte sensor frame. Without a start-up banner
        the version cannot be checked and a warning is logged.

        Implements: SVF-DEV-219, SVF-DEV-238
        """
        for line in banner:
            if "Host sim started" not in line:
                continue
            m = _BANNER_RE.search(line)
            version = int(m.group(1)) if m else None
            if version not in SUPPORTED_WIRE_PROTOCOLS:
                spoken = (f"wire protocol v{version}" if version is not None
                          else "an older wire protocol")
                raise RuntimeError(
                    f"obsw_sim speaks {spoken} ({line.strip()!r}); opensvf speaks "
                    f"{_supported_wire_protocols()} (openobsw v0.19 or later)")
            self.wire_protocol = version
            return
        logger.warning(
            "[obc-emu] no obsw_sim start-up banner: wire protocol version "
            f"not checked, {_supported_wire_protocols()} assumed")

    def teardown(self) -> None:
        self._alive = False
        if self._serial_dev is not None:
            try:
                self._serial_dev.close()
            except Exception:
                pass
            self._serial_dev = None
        if self._sock is not None:
            try:
                # close() alone does not wake the reader blocked in recv().
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass                              # the peer is already gone
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
        if self._proc is not None:
            try:
                if self._proc.stdin is not None:
                    self._proc.stdin.close()
            except Exception:
                pass
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2.0)
            except Exception:
                self._proc.kill()
            self._proc = None
        self._rx_q.put(None)
        if self._reader is not None:
            self._reader.join(timeout=2.0)
            self._reader = None
        if self._stderr_thread is not None:
            self._stderr_thread.join(timeout=2.0)
            self._stderr_thread = None
        logger.info("[obc-emu] Terminated")

    def do_step(self, t: float, dt: float) -> None:
        self._obt += dt

        self._send_sensor_frame(t)
        n_tcs = self._send_tcs(t)

        # Each frame sent to the binary produces exactly one 0xFF sync byte.
        # Drain the sensor-frame sync first (primary  -  governs desync counter),
        # then drain one sync per TC frame so the buffer never accumulates.
        tm_packets, synced = self._collect_until_sync(self._sync_timeout)
        if not synced:
            # A sim that exited is not a link problem: say so at once,
            # with its exit status and stderr (SVF-DEV-220).
            status = self._obsw_exited()
            if status is not None:
                self._link.obsw_exit_status = status
                report = self._stderr_report()
                logger.error(
                    f"[obc-emu] obsw_sim exited with status {status} "
                    f"at t={t:.3f}; {report}")
                raise RuntimeError(
                    f"obsw_sim exited with status {status} at t={t:.3f}; {report}")
            self._consecutive_desync += 1
            self._link.desyncs += 1
            logger.warning(
                f"[obc-emu] No sync at t={t:.3f} "
                f"(missed={self._consecutive_desync})"
            )
            if self._consecutive_desync >= MAX_DESYNC:
                report = (f"; {self._stderr_report()}"
                          if self._proc is not None else "")
                raise RuntimeError(
                    f"Lost sync: {self._consecutive_desync} consecutive "
                    f"ticks without 0xFF{report}"
                )
        else:
            self._consecutive_desync = 0

        # A TC frame whose 0xFF does not come is a sync loss too: the OBSW did
        # not finish with it, and a late 0xFF would be taken as the next
        # frame's. It makes the link unhealthy (SVF-DEV-225).
        for i in range(n_tcs):
            extra, tc_synced = self._collect_until_sync(timeout=1.0)
            tm_packets.extend(extra)
            if not tc_synced:
                self._link.tc_syncs_missed += 1
                logger.warning(
                    f"[obc-emu] No sync for TC frame {i + 1} of {n_tcs} "
                    f"at t={t:.3f}")

        for pkt in tm_packets:
            self._parse_tm(pkt, t)

        self.write_port("dhs.obc.mode",            float(self._mode))
        # Flight-software OBT from HK set 3; 0 until the first report.
        self.write_port("dhs.obc.obt",
                        float(self._obc_obt) if self._obc_obt is not None else 0.0)
        self.write_port("dhs.obc.watchdog_status", float(self._obc_watchdog_status))
        self.write_port("dhs.obc.memory_used_pct", float(self._obc_memory_used_pct))
        self.write_port("dhs.obc.health",          float(self._obc_health))
        self.write_port("dhs.obc.reset_count",     float(self._obc_reset_count))
        self.write_port("dhs.obc.cpu_load",        float(self._obc_cpu_load))
        self.write_port("obc.tm_output",           float(self._tm_seq))

    # ------------------------------------------------------------------ #
    # Sensor frame (type 0x02)                                            #
    # ------------------------------------------------------------------ #

    def _send_sensor_frame(self, t: float) -> None:
        """
        Pack ``obsw_sensor_frame_t`` from ``ParameterStore`` and send to OBSW.

        Reads MAG, ST, GYRO and the OBC thermal input from ``ParameterStore``.
        Status ports are thresholded at 0.5 to produce the ``uint8_t valid``
        flags in the C struct. The packed frame is sent as a type-0x02 typed
        frame.

        The thermal input (``dhs.obc_thermal.temperature_raw``, openobsw raw
        counts) is rounded and clamped to int16. Without a thermal input in
        the store ``thermal_valid`` is 0 and openobsw keeps its own
        ``obc_temperature``, which TC(20,1) still sets.

        Frame layout (50 bytes, little-endian, ``#pragma pack(1)``)::

            float mag_x, mag_y, mag_z;   uint8_t mag_valid;
            float st_q_w, x, y, z;       uint8_t st_valid;
            float gyro_x, y, z;          uint8_t gyro_valid;
            float sim_time;
            int16_t obc_temperature_raw; uint8_t thermal_valid;

        Implements: SVF-DEV-219
        """
        def _read(key: str, default: float = 0.0) -> float:
            e = self._store.read(key)
            return e.value if e is not None else default

        mag_x = _read("aocs.mag.field_x")
        mag_y = _read("aocs.mag.field_y")
        mag_z = _read("aocs.mag.field_z")
        mag_status = self._store.read("aocs.mag.status")
        mag_valid = 1 if mag_status is not None and mag_status.value > 0.5 else 0

        st_w = _read("aocs.str1.quaternion_w", 1.0)
        st_x = _read("aocs.str1.quaternion_x")
        st_y = _read("aocs.str1.quaternion_y")
        st_z = _read("aocs.str1.quaternion_z")
        st_valid_entry = self._store.read("aocs.str1.validity")
        st_valid = 1 if st_valid_entry is not None and st_valid_entry.value > 0.5 else 0

        gyro_x = _read("aocs.gyro.rate_x")
        gyro_y = _read("aocs.gyro.rate_y")
        gyro_z = _read("aocs.gyro.rate_z")
        gyro_status = self._store.read("aocs.gyro.status")
        gyro_valid = 1 if gyro_status is not None and gyro_status.value > 0.5 else 0

        thermal = self._store.read("dhs.obc_thermal.temperature_raw")
        thermal_status = self._store.read("dhs.obc_thermal.status")
        thermal_raw = 0
        thermal_valid = 0
        if thermal is not None and math.isfinite(thermal.value):
            thermal_raw = max(_INT16_MIN, min(_INT16_MAX, round(thermal.value)))
            thermal_valid = (1 if thermal_status is not None
                             and thermal_status.value > 0.5 else 0)

        frame = struct.pack(
            _SENSOR_FMT,
            mag_x, mag_y, mag_z, mag_valid,
            st_w, st_x, st_y, st_z, st_valid,
            gyro_x, gyro_y, gyro_z, gyro_valid,
            float(t),
            thermal_raw, thermal_valid,
        )
        self._write_typed_frame(FRAME_SENSOR, frame)

    # ------------------------------------------------------------------ #
    # TC building (type 0x01)                                             #
    # ------------------------------------------------------------------ #

    def _send_tcs(self, t: float) -> int:
        """Send queued TC frames to the binary. Returns the number of frames sent."""
        frames: list[bytes] = []

        mode_cmd = self.read_port("dhs.obc.mode_cmd")
        if mode_cmd >= 0.0:
            fid = _S8_MODE_FUNCTION.get(int(round(mode_cmd)))
            if fid is not None:
                frames.append(self._build_s8_perform(fid))
            else:
                logger.warning(
                    f"[obc-emu] mode_cmd={mode_cmd} has no openobsw S8 function; ignored")
            self._port_values["dhs.obc.mode_cmd"] = -1.0

        wdg_kick = self.read_port("dhs.obc.watchdog_kick")
        if wdg_kick > 0.5:
            frames.append(self._build_s17_ping())
            self._port_values["dhs.obc.watchdog_kick"] = 0.0

        time_sync = self.read_port("dhs.obc.time_sync_cmd")
        if time_sync >= 0.0:
            frames.append(self._build_s9_set_obt(time_sync))
            self._port_values["dhs.obc.time_sync_cmd"] = -1.0

        with self._tc_lock:
            frames.extend(self._tc_queue)
            self._tc_queue.clear()

        # The FreeRTOS TMTC task queue holds 4 TCs (TC_QUEUE_DEPTH in openobsw
        # src/task/tmtc.c). The OBSW rejects a TC that finds it full with
        # TM(1,2) 0x0008, so a larger burst can come back partly rejected.
        if len(frames) > _FREERTOS_TC_QUEUE_DEPTH:
            logger.warning(
                "[obc-emu] TC burst %d exceeds FreeRTOS queue depth %d at t=%.3f"
                "  -  up to %d may be rejected with TM(1,2) 0x0008 (queue full)",
                len(frames),
                _FREERTOS_TC_QUEUE_DEPTH,
                t,
                len(frames) - _FREERTOS_TC_QUEUE_DEPTH,
            )

        for frame in frames:
            self._write_typed_frame(FRAME_TC, frame)
        self._link.tc_sent += len(frames)
        return len(frames)

    def link_health(self) -> LinkHealth:
        """Communication counters since this adapter was created (SVF-DEV-214)."""
        self._link.obsw_stderr_tail = list(self._stderr_tail)
        return self._link

    def _build_s9_set_obt(self, obt_seconds: float) -> bytes:
        tc = PusService9.build_set_obt(obt_seconds, tc_apid=self._apid)
        return PusTcBuilder().build(tc)

    def _build_tc(self, service: int, subservice: int, app_data: bytes = b"") -> bytes:
        """PUS-C TC with this adapter's APID, a running sequence count and PEC."""
        self._tc_seq = (self._tc_seq + 1) % 16384
        return PusTcBuilder().build(PusTcPacket(
            apid=self._apid, sequence_count=self._tc_seq,
            service=service, subservice=subservice, app_data=app_data,
        ))

    def _build_s17_ping(self) -> bytes:
        return self._build_tc(17, 1)

    def _build_s8_recover_nominal(self) -> bytes:
        return self._build_s8_perform(_S8_FN_RECOVER_NOMINAL)

    def _build_s8_perform(self, function_id: int) -> bytes:
        """TC(8,1) perform function: function_id (u16 BE) + args_len 0."""
        return self._build_tc(8, 1, struct.pack(">HB", function_id, 0))

    def _write_typed_frame(self, frame_type: int, frame: bytes) -> None:
        """Send [type_byte][uint16 BE length][frame bytes] to obsw_sim."""
        payload = (
            bytes([frame_type]) +
            struct.pack(">H", len(frame)) +
            frame
        )
        if self._serial_dev is not None:
            try:
                self._serial_dev.write(payload)
            except Exception as e:
                logger.error(f"[obc-emu] serial write failed: {e}")
        elif self._sock is not None:
            try:
                self._sock.sendall(payload)
            except Exception as e:
                logger.error(f"[obc-emu] socket write failed: {e}")
        elif self._proc is not None and self._proc.stdin is not None:
            try:
                self._proc.stdin.write(payload)
                self._proc.stdin.flush()
            except Exception as e:
                logger.error(f"[obc-emu] stdin write failed: {e}")

    # ------------------------------------------------------------------ #
    # Stdout reader                                                        #
    # ------------------------------------------------------------------ #

    def _stdout_reader(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        try:
            while self._alive:
                b = proc.stdout.read(1)
                if not b:
                    break
                self._rx_q.put(b)
        except Exception as e:
            logger.debug(f"[obc-emu] reader: {e}")
        finally:
            self._rx_q.put(None)

    def _read_byte(self, timeout: float) -> Optional[int]:
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            try:
                chunk = self._rx_q.get(timeout=min(remaining, 0.05))
            except queue.Empty:
                continue
            if chunk is None:
                return None
            return chunk[0]

    def _parse_actuator(self, body: bytes) -> None:
        """
        Parse a type-0x03 actuator frame and inject it into the CommandStore.

        The length tells the version: 29 bytes is v4, 41 bytes is v5 with the
        thruster force. A frame of any other length is dropped with a warning.
        """
        if len(body) not in (_ACTUATOR_LEN, _ACTUATOR_V5_LEN):
            logger.warning(
                f"[obc-emu] Actuator frame of {len(body)} bytes dropped: expected "
                f"{_ACTUATOR_LEN} (v4) or {_ACTUATOR_V5_LEN} (v5)")
            return
        (mtq_x, mtq_y, mtq_z,
         rw_x,  rw_y,  rw_z,
         controller, sim_time) = struct.unpack_from(_ACTUATOR_FMT, body)
        if len(body) == _ACTUATOR_V5_LEN:
            thrust_x, thrust_y, thrust_z = struct.unpack_from("<3f", body, _ACTUATOR_LEN)
            self.thrust = (thrust_x, thrust_y, thrust_z)
        else:
            self.thrust = (0.0, 0.0, 0.0)

        # Which control law the flight software ran: 0 = B-dot, 1 = ADCS PD.
        if self._store is not None:
            self._store.write(name="svf.obc.actuator_controller", value=float(controller),
                              t=sim_time, model_id=self.equipment_id)

        if self._command_store is None:
            return

        self._command_store.inject("aocs.mtq.dipole_x", mtq_x,
                                   t=sim_time, source_id="obc-emu")
        self._command_store.inject("aocs.mtq.dipole_y", mtq_y,
                                   t=sim_time, source_id="obc-emu")
        self._command_store.inject("aocs.mtq.dipole_z", mtq_z,
                                   t=sim_time, source_id="obc-emu")
        self._command_store.inject("aocs.rw1.torque_cmd", rw_x,
                                   t=sim_time, source_id="obc-emu")
        self._command_store.inject("aocs.rw2.torque_cmd", rw_y,
                                   t=sim_time, source_id="obc-emu")
        self._command_store.inject("aocs.rw3.torque_cmd", rw_z,
                                   t=sim_time, source_id="obc-emu")

        ctrl_name = "bdot" if controller == 0 else "adcs"
        logger.debug(
            f"[obc-emu] actuator [{ctrl_name}] "
            f"mtq=[{mtq_x:.3e},{mtq_y:.3e},{mtq_z:.3e}] "
            f"rw=[{rw_x:.3e},{rw_y:.3e},{rw_z:.3e}]"
        )

    def _collect_until_sync(
        self, timeout: float
    ) -> tuple[list[bytes], bool]:
        """
        Read type-prefixed frames from the OBSW until the 0xFF sync byte.

        Called once per tick after sending the sensor and TC frames. Parses:

        - Type 0x03  -  actuator frame: injected into ``CommandStore``
        - Type 0x04  -  PUS TM packet: recorded in ``ParameterStore`` and
          passed to ``_parse_tm()``

        Args:
            timeout: Maximum wall-clock seconds to wait for the sync byte.

        Returns:
            Tuple of (list of raw TM packet bytes, synced: bool).
            ``synced`` is False if the timeout expired before seeing 0xFF.
        """
        packets: list[bytes] = []
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return packets, False

            frame_type = self._read_byte(remaining)
            if frame_type is None:
                return packets, False
            if frame_type == SYNC_BYTE:
                return packets, True

            b1 = self._read_byte(deadline - time.monotonic())
            b2 = self._read_byte(deadline - time.monotonic())
            if b1 is None or b2 is None:
                return packets, False
            length = (b1 << 8) | b2

            if length == 0 or length > 4096:
                logger.warning(
                    f"[obc-emu] Bad length {length} type=0x{frame_type:02X}"
                )
                continue

            body = bytearray()
            while len(body) < length:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return packets, False
                b = self._read_byte(remaining)
                if b is None:
                    return packets, False
                body.append(b)

            if frame_type == FRAME_TM:
                packets.append(bytes(body))
            elif frame_type == FRAME_ACTUATOR:
                self._parse_actuator(bytes(body))
            else:
                logger.warning(
                    f"[obc-emu] Unknown frame type 0x{frame_type:02X}"
                )

    # ------------------------------------------------------------------ #
    # TM parsing                                                           #
    # ------------------------------------------------------------------ #

    def _parse_tm(self, pkt: bytes, t: float) -> None:
        if len(pkt) < 10:
            return
        svc = pkt[7]
        subsvc = pkt[8]
        self._tm_seq += 1
        if self._store is not None:
            self._store.write(
                name=f"svf.tm.{svc}.{subsvc}.received",
                value=float(self._tm_seq),
                t=t,
                model_id=self.equipment_id,
            )
        # Forward raw TM to YAMCS if bridge is attached
        if self._yamcs_bridge is not None:
            try:
                self._yamcs_bridge.send_tm(pkt)
            except Exception:
                pass

        # Queue for campaign procedures (Gap 1). A packet that does not parse
        # is counted and logged, never silently discarded (SVF-DEV-214).
        self._link.tm_received += 1
        try:
            parsed = self._tm_parser.parse(pkt)
        except Exception as exc:
            self._link.tm_dropped += 1
            self._link.last_drop_reason = f"TM({svc},{subsvc}): {exc}"
            if self._link.tm_dropped == 1 or self._link.tm_dropped % 100 == 0:
                logger.error(f"[obc-emu] dropped TM packet #{self._link.tm_dropped}: "
                             f"{self._link.last_drop_reason}")
        else:
            self._link.tm_parsed += 1
            with self._tm_lock:
                self._tm_queue.append(parsed)
            self._notify_tm(parsed, t)

        if svc == 1:
            self._on_s1(subsvc, pkt, t)
        elif svc == 3 and subsvc == 25:
            self._on_s3_25(pkt, t)
        elif svc == 5:
            self._on_s5(subsvc, pkt, t)
        elif svc == 17 and subsvc == 2:
            logger.info(f"[obc-emu] TM(17,2) pong t={t:.3f}")

    def _on_s1(self, subsvc: int, pkt: bytes, t: float) -> None:
        labels = {1: "accepted", 2: "accept_failed",
                  7: "completed", 8: "completion_failed"}
        app = pkt[_APP_DATA_OFFSET:]
        if subsvc == 1:
            self._link.tc_accepted += 1
        elif subsvc == 7:
            self._link.tc_completed += 1
        if subsvc in (2, 8) and len(app) >= 6:
            request_id, code = struct.unpack_from(">IH", app, 0)
            self._link.tc_rejected[code] = self._link.tc_rejected.get(code, 0) + 1
            logger.warning(
                f"[obc-emu] TM(1,{subsvc}) {labels[subsvc]} request=0x{request_id:08X} "
                f"code=0x{code:04X} ({S1_FAILURE_CODES.get(code, 'unknown')}) t={t:.3f}")
            if self._store is not None:
                self._store.write(name=f"svf.tm.1.{subsvc}.last_code", value=float(code),
                                  t=t, model_id=self.equipment_id)
            return
        logger.debug(
            f"[obc-emu] TM(1,{subsvc}) {labels.get(subsvc, '?')} t={t:.3f}")

    def _on_s5(self, subsvc: int, pkt: bytes, t: float) -> None:
        """
        Log a TM(5,x) event and take a mode hint from a mode-transition event.

        The hint updates ``dhs.obc.mode`` until the next TM(3,25) set 3, which
        is the authoritative mode source and always overrides it. A hint never
        reaches ``obc_mode`` or the ``LinkHealth`` mode timeline; those record
        what housekeeping reported.

        Implements: SVF-DEV-216
        """
        if len(pkt) < _APP_DATA_OFFSET + 2:
            return
        event_id = struct.unpack_from(">H", pkt, _APP_DATA_OFFSET)[0]
        logger.info(
            f"[obc-emu] TM(5,{subsvc}) event=0x{event_id:04X} t={t:.3f}")
        hinted_mode = S5_MODE_EVENTS.get(event_id)
        if hinted_mode is not None:
            self._mode = hinted_mode

    def _on_s3_25(self, pkt: bytes, t: float) -> None:
        """
        Decode a TM(3,25) housekeeping report with its SRDB set layout.

        Every parameter of the set is written to the ParameterStore under its
        SRDB key (``dhs.obc.<parameter>``), raw as reported. A set without an
        SRDB layout is logged once and left undecoded. A report whose length
        is not what the layout says is not decoded at all, since every value
        after the mismatch would be wrong: it is counted in ``LinkHealth``
        and makes the link unhealthy.

        Implements: SVF-DEV-217
        """
        end = len(pkt) - (2 if self._tm_pec else 0)
        if end <= _APP_DATA_OFFSET:
            return
        set_id = pkt[_APP_DATA_OFFSET]
        hk_set = self._hk_sets.get(set_id)
        if hk_set is None:
            if set_id not in self._hk_unknown_sets:
                self._hk_unknown_sets.add(set_id)
                logger.warning(
                    f"[obc-emu] TM(3,25) set {set_id} has no SRDB layout; "
                    "its reports are not decoded")
            return

        data_len = end - _APP_DATA_OFFSET - 1
        if data_len != hk_set.data_len:
            self._link.hk_undecoded += 1
            self._link.last_hk_problem = (
                f"TM(3,25) set {set_id} ({hk_set.name}) carries {data_len} "
                f"parameter bytes, SRDB layout has {hk_set.data_len}")
            if self._link.hk_undecoded == 1 or self._link.hk_undecoded % 100 == 0:
                logger.error(f"[obc-emu] HK report #{self._link.hk_undecoded} not "
                             f"decoded: {self._link.last_hk_problem}")
            return

        values = hk_set.decode(pkt, _APP_DATA_OFFSET + 1)
        if self._store is not None:
            for param, value in zip(hk_set.parameters, values):
                self._store.write(
                    name=param.name, value=float(value),
                    t=t, model_id=self.equipment_id,
                )
        if set_id == _DHS_OBC_HK_SID:
            self._on_dhs_obc_hk(
                {p.obsw_name: v for p, v in zip(hk_set.parameters, values)}, t)

    def _on_dhs_obc_hk(self, hk: Mapping[str, Union[int, float]], t: float) -> None:
        """Mirror DHS OBC HK (set 3) into adapter state: the mode source."""
        mode = int(hk["obc_mode"])
        self._mode                 = mode
        self._obc_obt              = int(hk["obc_obt"])
        if not self._link.mode_changes or self._link.mode_changes[-1][1] != mode:
            self._link.mode_changes.append((t, mode))
        self._obc_watchdog_status  = int(hk["obc_watchdog_status"])
        self._obc_memory_used_pct  = int(hk["obc_memory_used_pct"])
        self._obc_health           = int(hk["obc_health"])
        self._obc_reset_count      = int(hk["obc_reset_count"])
        self._obc_cpu_load         = int(hk["obc_cpu_load"])
        if self._store is not None:
            # Unqualified names from before SVF-DEV-217, kept for existing
            # procedures and tests; dhs.obc.<name> is the SRDB key.
            for name in _DHS_OBC_HK_STATE:
                self._store.write(
                    name=name, value=float(hk[name]),
                    t=t, model_id=self.equipment_id,
                )
        logger.debug(
            f"[obc-emu] TM(3,25) mode={mode} obt={self._obc_obt} "
            f"wd={self._obc_watchdog_status} mem={self._obc_memory_used_pct}% "
            f"health={self._obc_health} reset={self._obc_reset_count} "
            f"cpu={self._obc_cpu_load}%"
        )

    # ── HilAdapter interface ──────────────────────────────────────────────────

    def connect(self) -> None:
        """Connection is established in initialise()  -  no-op here."""

    def disconnect(self) -> None:
        """Disconnection is handled in teardown()  -  no-op here."""

    def is_connected(self) -> bool:
        """Return True if the subprocess, socket, or serial port is alive."""
        if self._serial_dev is not None:
            return bool(self._serial_dev.is_open)
        if self._sock is not None:
            return True
        return self._proc is not None and self._proc.poll() is None

    def receive_tc(self, raw_tc: bytes, t: float = 0.0) -> list[PusTmPacket]:
        """
        Queue a TC for the binary. Safe to call from any thread.

        The TC is written on the simulation thread at the start of the next
        do_step(), and its TM arrives in that tick's responses (read them
        with get_tm_queue()). Writing from the caller's thread raced the
        simulation thread for the pipe and stalled the simulation.
        """
        with self._tc_lock:
            self._tc_queue.append(bytes(raw_tc))
        return []

    def get_tm_queue(self) -> list[PusTmPacket]:
        with self._tm_lock:
            packets = list(self._tm_queue)
            self._tm_queue.clear()
            return packets

    def get_tm_by_service(self, service: int, subservice: int) -> list[PusTmPacket]:
        with self._tm_lock:
            return [
                p for p in self._tm_queue
                if p.service == service and p.subservice == subservice
            ]
