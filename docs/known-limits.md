# Known limits

What opensvf does not do, or does not show, at this version. Each item was
checked against the source and the pinned openobsw release
(`.openobsw-version`); the documentation inventory (issue #199) is the
source of the list.

## Against the openobsw flight software

- **STM32H7 is not a closed-loop SIL target.** At openobsw v0.20 the
  STM32H7 FreeRTOS image drops every sensor frame (type `0x02`) and sends no
  actuator frame (type `0x03`); the superloop build takes only `sim_time`
  from a sensor frame. Socket mode connects and TCs work, so TC and HK
  procedures can run over Renode, but a closed attitude loop cannot.
- **The host sim watchdog never expires.** `obsw_sim` kicks its watchdog
  every tick, so event `0x0010` (`watchdog_expiry`) cannot be provoked and
  `dhs.obc.watchdog_status` stays 0 against `obsw_sim`.
- **The OBC thermal input is host sim only.** The `obc_temperature_raw` and
  `thermal_valid` fields of the sensor frame are used by `obsw_sim`;
  openobsw targets ignore them.
- **Wall-clock waits under Renode undercount.** Renode can run slower than
  real time (STM32H750 at about 0.4x in the devcontainer), while
  `ProcedureContext.expect_tm`, `wait_until` and the adapter sync timeout are
  wall-clock. Measure from packet OBT instead where it matters.

## Simulation

- **Reaction wheels in the dynamics: axes fixed, no gyroscopic term.**
  The `dynamics` model takes the torque of wheels `rw1`, `rw2`, `rw3` on the
  body x, y, z axes (`svf validate` warns about other IDs) and applies the
  opposite to the body. The gyroscopic term of the wheel momentum
  (`-w x h_rw`) is not applied: it needs the wheel momentum inside the
  opensvf-kde FMU. No test yet shows the ADCS PD controller pointing the
  spacecraft through the wheels.
- **The PyPI package does not contain the FMUs or the MySat-1 mission
  files.** With `pip install opensvf`, the dynamics model needs
  `SpacecraftDynamics.fmu` from the repository, named by `fmu:` in
  `spacecraft.yaml` or by `SVF_DYNAMICS_FMU`
  ([ICD](icd.md#if-2-fmi-20-co-simulation)).
- **Only b-dot is compared with openobsw.** An L3 test checks that the
  Python `bdot_controller`, given openobsw's high-pass filter time constant,
  commands the same dipoles as `obsw_sim` for the same magnetometer history.
  The ADCS PD controller has no Python counterpart to compare.

- **The OBC adapter uses fixed equipment IDs.** It fills the sensor frame
  from `mag`, `gyro` and `str1` and commands `mtq` and `rw1` to `rw3`; the
  dynamics model writes the true field for `mag`. Other IDs are not
  configurable; `svf validate` and loading a spacecraft warn about them
  ([port names](equipment.md#port-names)).

## OBC modes

- **The stub is not openobsw.** `ObcStub` reports openobsw's event IDs
  for mode transitions and `watchdog_expiry`, but it decides when, from its
  own state machine and watchdog. A stub-mode check of events or the
  watchdog says nothing about openobsw ([OBC modes](obc-modes.md#stub)).
- **Renode targets are not tested at the pinned release.** The CI Renode
  job pings the ZynqMP binary from the newest openobsw `main` build; no
  opensvf test runs against STM32H7 under Renode.
- **Serial transport is untested against a board.** It is reachable from
  Python only, and its unit test uses a fake port.

## Campaigns

- **L4 campaigns do not run in CI**, and every MySat-1 campaign uses the
  stub `spacecraft.yaml`.

## Observing the OBSW

- **No public raw TM hook.** `HilAdapter.add_tm_listener()` sees every
  decoded TM packet, not the raw bytes.
- **TM listener exceptions are not caught.** An exception raised by a TM
  listener escapes the simulation tick that delivered the packet.

## Development

- **The unit suite can abort at exit.** Rarely, pytest finishes with every
  test passed and then aborts with `corrupted double-linked list` while the
  interpreter shuts down (issue #215). Rerun it.

## Releases before 1.4.0

Versions before 1.4.0 have no versioned documentation. Their
[README](https://github.com/lipofefeyt/opensvf/blob/v1.3.0/README.md) and
[REQUIREMENTS.md](https://github.com/lipofefeyt/opensvf/blob/v1.3.0/REQUIREMENTS.md)
at the release tag describe them.
