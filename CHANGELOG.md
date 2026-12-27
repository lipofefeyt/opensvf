# Changelog

<!-- --8<-- [start:changelog] -->
Changes per release, newest first. Each version links its GitHub release,
which has the full notes. Requirement IDs refer to `REQUIREMENTS.md`.

## [1.5.0](https://github.com/lipofefeyt/opensvf/releases/tag/v1.5.0) - 2026-12-27

Aligned with openobsw v0.21. The OBC adapter also accepts wire protocol v5,
reaction wheel torque reaches the dynamics, and the SRDB's PUS parameter IDs
are checked against openobsw.

**Stub mode:** the stub OBC now reports openobsw's event IDs. A stub-mode
procedure that checked the old IDs must use the new ones (see Changed).

### Added

- the OBC adapter accepts wire protocol v5 as well as v4. v5
  (openobsw#182) appends the thruster force to the actuator frame (41 bytes
  instead of 29); the adapter decodes it but does not feed it to the
  dynamics yet (#248). An actuator frame of any other length is now dropped
  with a warning; before, only shorter ones were. `checkcons --obsw` accepts
  either frame, and `docs/compatibility.yaml` takes a list of versions
  (#249, SVF-DEV-238).
- reaction wheel torque reaches the body. The wheel model outputs
  its momentum and the torque it took; the dynamics model applies the
  opposite torque for wheels `rw1`, `rw2`, `rw3` (body x, y, z). The
  gyroscopic term of the wheel momentum is not applied yet (#227,
  SVF-DEV-234).
- the dynamics model takes its FMU from `fmu:` in
  `spacecraft.yaml` (relative to that file) or `SVF_DYNAMICS_FMU`, so it runs
  from `pip install opensvf`; `svf validate` reports a missing FMU
  (#228, SVF-DEV-230).
- the Python b-dot controller has openobsw's B-dot high-pass
  filter (`hpf_tau`, `aocs.ctrl.bdot_hpf_tau`; off by default), and an L3
  test checks it commands the same dipoles as `obsw_sim`, tick by tick
  (#226, SVF-DEV-232).
- TM(1,2) failure code `0x0008` ("busy: TC queue full") in
  `S1_FAILURE_CODES`, so the console and link health name it. openobsw sends
  it when its FreeRTOS TC queue is full (openobsw#152).
- a unit test keeps the names the OrbitFabric recovery-evidence
  PoC imports from `tests/system/test_obsw_alignment.py` and the OBC models
  (`ThermalHarness`, the thermal constants, `adapter._store`, ...); the
  system tests page lists them (SVF-DEV-239).

### Changed

- pinned to openobsw v0.21: no wire protocol or SRDB change;
  TM packet sequence counts are now one sequence per TM store, in downlink
  order (openobsw#151). Nothing in opensvf checked them per service. L3 and
  `checkcons --obsw` pass against v0.21. `docs/compatibility.yaml` takes an
  `unreleased` first row for a pin that moved since the last release, which
  `checkcons` and the compatibility page check instead of the released row
  (SVF-DEV-237).
- the stub OBC reports openobsw's event IDs: mode transitions
  as `0x0002`, `0x0004`, `0x0005` (before, `0x0010` + mode) and a watchdog
  reset as `0x0010` `watchdog_expiry` then `0x0002`; its watchdog warning is
  now `0xF001` and PAYLOAD entry `0xF003`. A stub-mode procedure that checked
  the old IDs must use the new ones; `checkcons` check 8 now compares the
  stub's events with openobsw (#225, SVF-DEV-229).
- `freertos_hil_campaign.yaml` runs on `spacecraft_hil.yaml`
  (pipe mode, `bin/obsw_sim`) instead of the stub, and the L3 suite runs it
  (#230, SVF-DEV-231).
- `DdsSyncProtocol.close()` no longer pretends to delete the
  DDS participant (it called CycloneDDS's `_delete` without the handle and
  ignored the error). Deleting DDS entities mid-session corrupts the heap
  with CycloneDDS 11.0.1, so none is deleted while a session runs: the
  plugin holds participants until the session ends, as it in effect always
  did; code and docs now say so (#243, SVF-DEV-236).

### Fixed

- SRDB parameter IDs that openobsw gives other parameters. The
  b-dot dipole limit `aocs.ctrl.bdot_max_dipole` is now 0x3020, openobsw's
  `mtq_max_dipole` (it was 0x20A1, openobsw's `adcs_kp`); `aocs.fdir.*`
  moved to 0x20D0-0x20D2, `aocs.body.omega_*` to 0x20E0-0x20E3 and
  `ttc.sbt.*` to 0x3040-0x3047. SRDB parameters that are openobsw parameters
  name them (`obsw:`), and `checkcons` check 11 compares the IDs with
  openobsw (#237, SVF-DEV-233).
- the test suite's random exit aborts (`corrupted double-linked
  list`), hangs and `test_fixtures` failures: a serial-transport test left
  the OBC adapter's serial reader spinning for the rest of the session. The
  reader no longer spins on an idle port, and a test that leaves a thread
  running now fails (#215, SVF-DEV-235).
- in socket mode the OBC adapter's `teardown()` took 2 s and left
  its reader thread and the connection to Renode open, because closing a
  socket does not wake a thread waiting on it. The Renode CI job, which runs
  on `main` only, had failed on the leaked thread since #242 (SVF-DEV-235).
- `svf console`'s `obt` command sent TC(9,128) with the 4 bytes
  of seconds only. openobsw needs 6: up to v0.21 it read the packet CRC as
  the missing fine time, and since openobsw#176 it rejects the TC with
  `0x0005`. The command now sends the fine time too, so `obt 1000.5` works.
- `svf console -c` and `--script` printed the closing `status`
  twice when the script ended with `status` (#229).
- the warning for a TC burst over the openobsw FreeRTOS queue
  depth said the OBSW may drop the extra TCs. Since openobsw#152, the OBSW
  rejects each extra TC with TM(1,2) `0x0008`, and the warning, its comments
  and SVF-DEV-176 now say that.
- the `checkcons` and `checkcons-full` aliases exited 0 even when
  the check reported errors, because `tools/srdb_consistency_check.py`
  dropped the exit code. `python -m svf.tools.checkcons`, which CI runs, was
  not affected.
- the known limit "the unit suite can abort at exit" is gone: its
  cause was fixed (#215, SVF-DEV-235). The plugin page's session teardown
  section now says what #243 made true: no DDS entity is deleted while a
  session runs, and the plugin releases the participants when it ends
  (SVF-DEV-236).

## [1.4.0](https://github.com/lipofefeyt/opensvf/releases/tag/v1.4.0) - 2026-11-29

The documentation release: a versioned site that says only what the code
does, built and checked in CI, with openobsw v0.20.

- **Documentation site** (#211 to #213, #216 to #218, #220, #222): pinned MkDocs toolchain with a
  strict build and a link check on every pull request; pages in five
  sections, shared with openobsw; reference pages generated from the sources
  (compatibility, equipment and fidelity, YAMCS mission database, PUS
  services, validation tables); the ICD links openobsw's frame definitions at
  the pinned release; every page checked against the code; new pages:
  integrate your flight software, OBC modes, validation, system tests, known
  limits. Every `svf` import shown in the docs is executed in CI, and the
  longer examples are files that tests run (SVF-DEV-222 to 224).
- **Data pack PDFs** (#220, SVF-DEV-226): the ADD, SVS and ICD are built from
  the site pages and attached to each release.
- **`checkcons`** (#214, SVF-DEV-221): reads the C frame structs from
  openobsw's `sim/sensor_inject.h` only; a new check 10 keeps the
  compatibility page and the README in step with `.openobsw-version`; CI runs
  `checkcons --obsw` against the pinned openobsw.
- **Missed TC syncs** (#219, SVF-DEV-225): a TC frame without its `0xFF` is
  counted in `LinkHealth` (`tc_syncs_missed`) and makes the link unhealthy;
  before, only the sensor frame's sync was counted.
- **MySat-1 sensors reach the flight software** (SVF-DEV-228): the
  magnetometer, gyroscope and magnetorquer are named `mag`, `gyro` and `mtq`,
  the IDs the OBC adapter uses; before, `spacecraft_hil.yaml` gave `obsw_sim`
  zero, invalid sensor fields, and TC-AOCS-001, TC-DEMO-001 and TC-DEMO-002
  failed in stub mode. `svf validate` and loading warn about other IDs.
  Procedures that used `aocs.mag1.*` or `aocs.gyro1.*` must use
  `aocs.mag.*` and `aocs.gyro.*`.
- `CHANGELOG.md`; a shorter README that links the site; CONTRIBUTING
  corrected.

## [1.3.0](https://github.com/lipofefeyt/opensvf/releases/tag/v1.3.0) - 2026-11-23

Recovery evidence, with openobsw v0.19 and pinned to v0.20.

- Wire protocol v4 and an OBC thermal input: the 50-byte sensor frame with
  `obc_temperature_raw` and `thermal_valid`, from the new `obc_thermal`
  model; the adapter refuses an `obsw_sim` that names another protocol
  (SVF-DEV-219).
- Housekeeping decoded from the SRDB set layouts into `dhs.obc.*`; a report
  that does not match its layout makes the link unhealthy (SVF-DEV-217).
- S5 mode events on openobsw's IDs `0x0002`, `0x0004`, `0x0005`; HK set 3
  stays the authoritative mode (SVF-DEV-216).
- Step events in the campaign JSON (SVF-DEV-218).
- `duration_s` equipment faults expire (SVF-DEV-132).
- A sim that exits is reported at once with its exit status and stderr
  (SVF-DEV-220).
- L3 tests: TM header time follows OBT; one mode event per commanded
  transition.
- The Renode ZynqMP CI job tests something or fails.

## [1.2.1](https://github.com/lipofefeyt/opensvf/releases/tag/v1.2.1) - 2026-11-01

- `svf console`: drive the spacecraft by hand, every decoded TM printed,
  TC verification tied to its TC (SVF-DEV-215).
- OBSW link health in every campaign result; a PASS on a link that dropped
  TM or lost sync becomes FAIL (SVF-DEV-214).
- `HilAdapter.add_tm_listener()`.
- `spacecraft_hil.yaml` uses `bin/obsw_sim` built from the pinned openobsw.

## [1.2.0](https://github.com/lipofefeyt/opensvf/releases/tag/v1.2.0) - 2026-10-31

Aligned with openobsw v0.18; the path to the real flight software, which the
stub never exercised, fixed.

- Mode constants follow openobsw's SRDB: STANDBY 0, SAFE 1, NOMINAL 2;
  PAYLOAD moves to 3.
- TM is parsed without a Packet Error Control field; before, every
  `obsw_sim` packet was dropped (SVF-DEV-205, 206).
- Adapter TCs built with `PusTcBuilder`; before, openobsw rejected them
  (SVF-DEV-207).
- `receive_tc()` queues; a TC from a procedure or YAMCS no longer freezes the
  simulation (SVF-DEV-208).
- Temporal monitors observe every write (SVF-DEV-213).
- `ensure_nominal()`, named TM(1,2) failure codes, S11/S12/S19 verified
  against `obsw_sim` (SVF-DEV-209 to 211).
- CI runs L3 against the openobsw release in `.openobsw-version`
  (SVF-DEV-212).

## [1.1.0](https://github.com/lipofefeyt/opensvf/releases/tag/v1.1.0) - 2026-10-24

- SMP-aligned model interface: `ISmpModel` through `SmpEquipmentMixin`, the
  ECSS-E-ST-40-07C component states, `checksmp` (M50, M63). Alignment, not
  SMP compliance.
- PUS S15 and S23 (M51); S6 and S8, wire-compatible with openobsw (M52).
- Breaking: `SmpState.INITIALISED`, `EXECUTING` and `TERMINATED` removed.

## [1.0.0](https://github.com/lipofefeyt/opensvf/releases/tag/v1.0.0) - 2026-10-24

- Closed-loop detumbling (M49): rigid-body dynamics, B-field rotated into
  the body frame; the YAMCS demo detumbles.

## Before 1.0

| Version | Date | Release |
|---|---|---|
| [0.9.0](https://github.com/lipofefeyt/opensvf/releases/tag/v0.9.0) | 2026-06-19 | YAMCS end-to-end demo, XTCE packet decoding (M48) |
| [0.8.0](https://github.com/lipofefeyt/opensvf/releases/tag/v0.8.0) | 2026-06-06 | FreeRTOS HIL, F3 sensor fidelity, SRDB control layer |
| [0.7.1](https://github.com/lipofefeyt/opensvf/releases/tag/v0.7.1) | 2026-05-23 | Packaging fixes |
| [0.7.0](https://github.com/lipofefeyt/opensvf/releases/tag/v0.7.0) | 2026-05-23 | YAMCS integration, MySat-1 reference mission, toolchain |
| [0.6.0](https://github.com/lipofefeyt/opensvf/releases/tag/v0.6.0) | 2026-04-11 | ADCS closed loop |
| [0.5.0](https://github.com/lipofefeyt/opensvf/releases/tag/v0.5.0) | 2026-04-08 | |
| [0.4.0](https://github.com/lipofefeyt/opensvf/releases/tag/v0.4.0) | 2026-04-07 | |
| [0.3.0](https://github.com/lipofefeyt/opensvf/releases/tag/v0.3.0) | 2026-04-03 | |
| [0.2.0](https://github.com/lipofefeyt/opensvf/releases/tag/v0.2.0) | 2026-04-04 | |
| [0.1.0](https://github.com/lipofefeyt/opensvf/releases/tag/v0.1.0) | 2026-03-26 | First release |
<!-- --8<-- [end:changelog] -->
