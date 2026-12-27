# SVF Development Requirements

> **Status:** v1.2
> **Last updated:** 2026-07
> **Author:** lipofefeyt

---

## Overview

This document defines the development requirements for the Software Validation Facility (SVF) platform itself and for the spacecraft models validated by SVF.

Requirements are identified by a prefix followed by a zero-padded sequence number. Each requirement belongs to a functional area indicated by the area tag in square brackets.

### Functional Areas

| Tag | Area |
|---|---|
| [SIM] | Simulation Core |
| [KDE] | Dynamics and Kinematics Environment |
| [ABS] | Abstraction Layer |
| [BUS] | Communication Bus, Parameter Store & Command Store |
| [SDB] | Spacecraft Reference Database (SRDB) |
| [EQP] | Generic Equipment Contract |
| [EPS] | EPS Spacecraft Models |
| [1553] | MIL-STD-1553 Bus |
| [PUS] | PUS TM/TC |
| [OBC] | OBC DHS behaviour |
| [PCDU] | Power Conditioning and Distribution Unit |
| [ST] | Star Tracker |
| [SBT] | S-Band Transponder |
| [RW] | Reaction Wheel |
| [ORC] | Test Orchestration |
| [CAM] | Campaign Manager |
| [MOD] | Model Authoring |
| [REP] | Reporting & Traceability |
| [SYS] | System & Infrastructure |
| [PRF] | Performance & Timing Validation |
| [LNK] | Hard-Line / Discrete-Analog Interfaces |

### Requirement Status Values

| Status | Meaning |
|---|---|
| DRAFT | Under discussion, not yet baselined |
| BASELINED | Agreed and frozen for current milestone |
| IMPLEMENTED | Closed by a committed and merged implementation |
| DEFERRED | Out of scope for current milestone, retained for future |
| SUPERSEDED | Replaced by a later requirement |

---

## Simulation Core Requirements [SIM]

**SVF-DEV-001** `[SIM]` `IMPLEMENTED`
The simulation master shall support loading and instantiating FMUs compliant with the FMI 3.0 standard.

**SVF-DEV-002** `[SIM]` `IMPLEMENTED`
The simulation master shall support fixed-timestep execution of a single FMU.

**SVF-DEV-003** `[SIM]` `DRAFT`
The simulation master shall support variable-timestep execution where the FMU exposes a step-size negotiation interface.

**SVF-DEV-004** `[SIM]` `IMPLEMENTED`
The SimulationMaster shall accept an optional WiringMap defining connections between equipment OUT ports and IN ports. After each tick the master shall copy OUT port values to connected IN ports via CommandStore. Wiring shall be validated at run() time before the first tick.

**SVF-DEV-004b** `[SIM]` `DEFERRED`
The SimulationMaster shall support SSP (System Structure and Parameterization) files as an alternative to programmatic wiring maps. Assigned to M8.

**SVF-DEV-005** `[SIM]` `IMPLEMENTED`
The simulation master shall record all FMU output variables to a time-stamped CSV log for each simulation run.

**SVF-DEV-006** `[SIM]` `IMPLEMENTED`
The simulation master shall expose a clean start, step, and teardown lifecycle API consumable by the test orchestration layer.

**SVF-DEV-007** `[SIM]` `IMPLEMENTED`
The simulation master shall handle FMU initialisation errors gracefully and report them with sufficient detail to identify the failing FMU and variable.

**SVF-DEV-008** `[SIM]` `DEFERRED`
The simulation master shall support FMI 3.0 Scheduled Execution mode for deterministic clock-driven stepping.

**SVF-DEV-120** `[SIM]` `IMPLEMENTED`
The platform shall provide a MonteCarloRunner that executes a user-supplied
simulation factory function N times with different integer seeds, collecting
metrics from each run. The runner shall support parallel execution via
ProcessPoolExecutor. Results shall include per-run metrics, statistical
summary (mean, std, percentiles), and a pass rate for boolean metrics.
Results shall be serialisable to JSON.


---

## Kinematics & Dynamics Environment Requirements [KDE]

**KDE-001** `[KDE]` `IMPLEMENTED`
The platform shall provide a 6-DOF rigid body kinematics and dynamics engine wrapped as an FMI Co-Simulation FMU.

**KDE-002** `[KDE]` `IMPLEMENTED`
The KDE FMU shall accept a 3-axis mechanical torque input vector (Nm) to drive rotational integration.

**KDE-003** `[KDE]` `IMPLEMENTED`
The KDE FMU shall numerically integrate and output the spacecraft attitude (quaternion) and angular velocity (rad/s) over time.

**KDE-004** `[KDE]` `IMPLEMENTED`
The KDE FMU shall compute and output the localized environmental magnetic field vector (Tesla) in the spacecraft body frame.

---

## Abstraction Layer Requirements [ABS]

**SVF-DEV-009** `[ABS]` `IMPLEMENTED`
The platform shall define a TickSource abstract interface with start() and stop() methods.

**SVF-DEV-010** `[ABS]` `IMPLEMENTED`
The platform shall provide a SoftwareTickSource implementation of TickSource.

**SVF-DEV-011** `[ABS]` `IMPLEMENTED`
The platform shall define a SyncProtocol abstract interface with wait_for_ready(), publish_ready(), and reset() methods.

**SVF-DEV-012** `[ABS]` `IMPLEMENTED`
The platform shall provide a DdsSyncProtocol implementation of SyncProtocol using KEEP_ALL QoS.

**SVF-DEV-013** `[ABS]` `IMPLEMENTED`
The platform shall define a ModelAdapter abstract interface. Equipment extends ModelAdapter so every equipment model is directly driveable by SimulationMaster.

**SVF-DEV-014** `[ABS]` `IMPLEMENTED`
The platform shall provide FmuEquipment wrapping an FMI 3.0 FMU as Equipment.

**SVF-DEV-015** `[ABS]` `IMPLEMENTED`
The platform shall provide NativeEquipment wrapping a Python step function as Equipment.

**SVF-DEV-016** `[ABS]` `IMPLEMENTED`
The SimulationMaster shall accept TickSource, SyncProtocol, and a list of ModelAdapters via constructor injection.

**SVF-DEV-017** `[ABS]` `DEFERRED`
The platform shall provide a RealtimeTickSource driven by RT_PREEMPT timer. Assigned to M9.

**SVF-DEV-018** `[ABS]` `IMPLEMENTED`
The platform shall provide a SharedMemorySyncProtocol using a lock-free shared memory layout. Implemented in M41.

---

## Communication Bus, Parameter Store & Command Store Requirements [BUS]

**SVF-DEV-020** `[BUS]` `IMPLEMENTED`
The communication bus shall be implemented over Eclipse Cyclone DDS for tick synchronisation.

**SVF-DEV-021** `[BUS]` `IMPLEMENTED`
The bus shall define a standard topic naming convention: SVF/Sim/Tick, SVF/Sim/Ready/{model_id}.

**SVF-DEV-022** `[BUS]` `IMPLEMENTED`
The SimTick topic shall carry: simulation time t (float) and timestep dt (float).

**SVF-DEV-023** `[BUS]` `IMPLEMENTED`
The SimReady topic shall carry: model_id (bounded string) and acknowledged time t (float).

**SVF-DEV-024** `[BUS]` `SUPERSEDED`
Superseded by SVF-DEV-031. DDS telemetry publishing replaced by ParameterStore writes.

**SVF-DEV-025** `[BUS]` `DEFERRED`
The CommandSample DDS topic shall carry: time t, variable name, and value.

**SVF-DEV-026** `[BUS]` `IMPLEMENTED`
All DDS writers and readers for synchronisation shall use KEEP_ALL QoS.

**SVF-DEV-027** `[BUS]` `DEFERRED`
The bus shall support deadline monitoring.

**SVF-DEV-028** `[BUS]` `IMPLEMENTED`
The bus integration shall be implemented as a plugin.

**SVF-DEV-029** `[BUS]` `DEFERRED`
A CCSDS adapter plugin shall bridge DDS topics to CCSDS APID-addressed TM/TC streams. Assigned to M10.

**SVF-DEV-030** `[BUS]` `DEFERRED`
A SpaceWire adapter plugin shall bridge DDS topics to SpaceWire packets. Assigned to M10.

**SVF-DEV-031** `[BUS]` `IMPLEMENTED`
The platform shall implement a thread-safe ParameterStore as the central state store for all simulation outputs.

**SVF-DEV-032** `[BUS]` `IMPLEMENTED`
Each ParameterStore entry shall carry: value (float), timestamp (float), and model_id (string).

**SVF-DEV-033** `[BUS]` `IMPLEMENTED`
The ParameterStore shall expose write(), read(), and snapshot() methods. read() returns the last written value regardless of when the reader connects.

**SVF-DEV-034** `[BUS]` `DEFERRED`
The platform shall provide an optional ParameterStoreDdsBridge for external inspection tools. Assigned to M10.

**SVF-DEV-035** `[BUS]` `IMPLEMENTED`
The platform shall implement a CommandStore separate from the ParameterStore.

**SVF-DEV-036** `[BUS]` `IMPLEMENTED`
Each CommandEntry shall carry: name, value, t, source_id, consumed flag. take() shall be atomic.

**SVF-DEV-037** `[BUS]` `IMPLEMENTED`
The platform shall provide a PUS TM/TC adapter implementing ECSS-E-ST-70-41C. Assigned to M7.

**SVF-DEV-038** `[BUS]` `IMPLEMENTED`
The platform shall provide bus protocol adapters. MIL-STD-1553 implemented in M6. SpaceWire and CAN deferred to M10.

**SVF-DEV-159** `[BUS]` `IMPLEMENTED`
`OBCEmulatorAdapter._parse_tm()` shall append each successfully parsed `PusTmPacket` to a thread-safe internal queue. `get_tm_queue()` shall atomically drain and return all queued packets, leaving the queue empty after the call.

**SVF-DEV-160** `[BUS]` `IMPLEMENTED`
`OBCEmulatorAdapter` shall parse incoming TM(3,25) housekeeping packets (set_id=3) and update the `dhs.obc.watchdog_status`, `dhs.obc.memory_used_pct`, `dhs.obc.health`, `dhs.obc.reset_count`, and `dhs.obc.cpu_load` OUT ports from the HK fields.

**SVF-DEV-161** `[BUS]` `IMPLEMENTED`
`OBCEmulatorAdapter` shall raise `RuntimeError` after `MAX_DESYNC` (3) consecutive simulation ticks where the 0xFF sync byte is not received within `sync_timeout`. The desync counter shall reset to zero on any tick where sync is achieved.

---

## Spacecraft Reference Database Requirements [SDB]

**SVF-DEV-090** `[SDB]` `IMPLEMENTED`
The platform shall implement a ParameterDefinition schema covering: name, description, unit, dtype, valid_range, classification (TM/TC), domain, model_id, and PUS mapping.

**SVF-DEV-091** `[SDB]` `IMPLEMENTED`
The platform shall provide YAML baseline parameter definitions for EPS, AOCS, TTC, OBDH, and Thermal domains.

**SVF-DEV-092** `[SDB]` `IMPLEMENTED`
The platform shall provide an SrdbLoader that parses YAML into typed ParameterDefinition objects with schema validation.

**SVF-DEV-093** `[SDB]` `IMPLEMENTED`
The SRDB shall support mission-level YAML overrides. Classification (TM/TC) cannot be changed by mission overrides.

**SVF-DEV-094** `[SDB]` `IMPLEMENTED`
The ParameterStore shall optionally accept an Srdb instance and warn when values fall outside valid_range.

**SVF-DEV-095** `[SDB]` `IMPLEMENTED`
The platform shall warn when a model writes to a TC-classified parameter or a test procedure injects to a TM-classified parameter.

**SVF-DEV-096** `[SDB]` `IMPLEMENTED`
The SRDB shall support raw-to-engineering calibration definitions. Two curve types are supported: polynomial (Horner evaluation of coefficient tuple) and table (piecewise-linear interpolation with endpoint clamping). Calibration is an optional field on ParameterDefinition; SrdbLoader parses calibration blocks from YAML and preserves them through mission override merges.

**SVF-DEV-097** `[SDB]` `DEFERRED`
The platform shall provide an XTCE 1.2 export adapter. Assigned to M10.

**SVF-DEV-098** `[SDB]` `DEFERRED`
The platform shall provide a MIB import adapter. Assigned to M10.

**SVF-DEV-180** `[SDB]` `BASELINED`
The SRDB `dhs.obc.freertos.*` parameter namespace shall reserve PUS parameter IDs 0x4020–0x402F for FreeRTOS-specific runtime telemetry (task stack high-water marks, tick miss counter, context switch rate). No openobsw implementation is required at this milestone; the reservation prevents future parameter ID collisions when openobsw begins emitting FreeRTOS health metrics. Assigned to M43.

**SVF-DEV-181** `[SIM]` `BASELINED`
The SVF shall provide a minimal rigid-body attitude dynamics integrator (`make_rigid_body_dynamics`) that propagates spacecraft angular velocity and quaternion attitude using Euler's equation and first-order Euler integration. The integrator shall accept MTQ torque in body frame as input, rotate the NED orbital B-field into body frame using the integrated attitude quaternion, and output body angular velocity, attitude quaternion, and body-frame B-field. No external physics engine (KDE FMU) shall be required. The model shall close the B-dot detumbling loop such that omega_norm decreases monotonically over a 600-second simulation with default 3U CubeSat inertia. Assigned to M49.

**SVF-DEV-182** `[SMP]` `BASELINED`
The SVF shall define an `ISmpModel` abstract base class aligned with the SMP IComponent lifecycle (ECSS-E-ST-40-07C §5.2.3.1). The interface shall declare exactly the five ComponentStateKind states of Table 5-2 (`Created`, `Publishing`, `Configured`, `Connected`, `Disconnected`) as a `SmpState` enum, a frozen `SmpField` dataclass carrying name, kind, direction, unit, and description, and four abstract lifecycle methods: `smp_publish()`, `smp_configure()`, `smp_connect()`, and `smp_disconnect()`. Assigned to M50; corrected in M63.

**SVF-DEV-187** `[SMP]` `BASELINED`
The SVF shall provide an L2 round-trip smoke test (`tests/integration/test_smp_roundtrip.py`) that verifies the SMP-aligned lifecycle is transparent to simulation correctness. A `MinimalSmpHost` class shall implement the minimal Python simulation-environment hosting contract (publish, configure, connect, initialise, step). Tests shall verify: (1) state is CONNECTED after host initialise; (2) OUT port store values after N steps are identical whether the model is run via MinimalSmpHost or the direct Equipment path; (3) Output SmpField names appear as written ParameterStore entries after stepping; (4) a NativeEquipment ISmpModel runs correctly alongside a FmuEquipment (`SimpleCounter.fmu`) co-model. Assigned to M50.

**SVF-DEV-186** `[SMP]` `BASELINED`
The SVF shall provide parametrized L1 contract tests (`tests/unit/test_smp_contracts.py`) that verify every native simulation model and bus adapter satisfies the `ISmpModel` interface. Tests shall cover: (1) the model is an `ISmpModel` instance; (2) initial state is `CREATED`; (3) `smp_publish()` registers a non-empty field catalogue; (4) all catalogue fields have `kind="Float64"`; (5) the full `publish -> configure -> connect` lifecycle advances state to `CONNECTED`. The test matrix shall include all AOCS sensors and actuators, the B-dot controller, rigid-body dynamics, all EPS models, thermal, TTC, OrbitalEnvironment, and all three bus adapters (CAN, MIL-STD-1553, SpaceWire). Assigned to M50.

**SVF-DEV-185** `[SMP]` `BASELINED`
The SVF shall provide a `generate_smpconf` tool (`tools/generate_smpconf.py`) that reads a `spacecraft.yaml` and produces a well-formed SMP-aligned Assembly XML document. The assembly shall declare one `Instance` element per equipment entry, with a `TypeName` of the form `opensvf.<domain>.<equipment_id>` resolved from the SRDB. When `wiring.auto` is true the `Connections` element shall carry a descriptive comment; when an explicit wiring file is referenced its connections shall be emitted as `Connect` elements. The SVF shall also provide a `checksmp` command that verifies `smp/opensvf.smpcat` exists, is well-formed XML in the opensvf SMP-aligned namespace, and has a field count matching the current SRDB. Assigned to M50.

**SVF-DEV-184** `[SMP]` `BASELINED`
The SVF shall provide a `generate_smpcat` tool (`tools/generate_smpcat.py`) that produces a well-formed SMP-aligned Catalogue XML document (namespace `urn:opensvf:smp-aligned:1`, see SVF-DEV-203) from the SRDB baseline. The catalogue shall group parameters by domain into `Package` elements and by subsystem into `Model` elements. Each SRDB parameter shall appear as a `Field` element carrying `Type="Float64"`, a `Kind` of `Output` for TM parameters or `Input` for TC parameters, and a `Unit` attribute when the SRDB entry has a non-empty unit. The total field count shall equal the number of SRDB parameters. Assigned to M50.

**SVF-DEV-183** `[SMP]` `BASELINED`
The SVF shall provide a `SmpEquipmentMixin` class that, when mixed with `Equipment`, implements `ISmpModel` by deriving the SMP-aligned field catalogue from the equipment's declared ports. `smp_publish()` shall convert each `PortDefinition` to an `SmpField(kind="Float64")`, preserving direction, unit, and description. `smp_configure()`, `smp_connect()` and `smp_disconnect()` shall advance the lifecycle state machine (guarded per SVF-DEV-202) and otherwise be no-ops by default. The pre-publish state shall be `Created`. Assigned to M50.

---

## Generic Equipment Contract Requirements [EQP]

**EQP-001** `[EQP]` `IMPLEMENTED`
Equipment shall declare all ports via _declare_ports() before initialise() is called. Duplicate port names shall raise ValueError.

**EQP-002** `[EQP]` `IMPLEMENTED`
Equipment.write_port() shall only accept OUT-direction ports.

**EQP-003** `[EQP]` `IMPLEMENTED`
Equipment.read_port() shall accept any declared port. Undeclared ports raise ValueError.

**EQP-004** `[EQP]` `IMPLEMENTED`
Equipment.receive() shall only accept IN-direction ports.

**EQP-005** `[EQP]` `IMPLEMENTED`
Equipment.on_tick() shall read CommandStore entries into IN ports before calling do_step().

**EQP-006** `[EQP]` `IMPLEMENTED`
Equipment.on_tick() shall write all OUT port values to ParameterStore after do_step() completes.

**EQP-007** `[EQP]` `IMPLEMENTED`
Equipment.on_tick() shall call SyncProtocol.publish_ready() after ParameterStore writes.

**EQP-008** `[EQP]` `IMPLEMENTED`
FmuEquipment shall translate FMU variable names to port names via an optional parameter_map.

**EQP-009** `[EQP]` `IMPLEMENTED`
FmuEquipment.do_step() shall apply all IN port values to FMU inputs before doStep(). FMU outputs read into OUT ports after doStep().

**EQP-010** `[EQP]` `IMPLEMENTED`
NativeEquipment shall call step_fn(equipment, t, dt) on each tick.

**EQP-011** `[EQP]` `IMPLEMENTED`
All port values shall default to 0.0 before the first write or receive.

**EQP-012** `[EQP]` `IMPLEMENTED`
Equipment.teardown() shall be safe to call even if initialise() was never called.

---

## EPS Spacecraft Model Requirements [EPS]

**EPS-001** `[EPS]` `IMPLEMENTED`
SolarArrayFmu shall produce generated_power proportional to solar_illumination.

**EPS-002** `[EPS]` `IMPLEMENTED`
SolarArrayFmu shall produce generated_power = 0.0 when solar_illumination = 0.0.

**EPS-003** `[EPS]` `IMPLEMENTED`
SolarArrayFmu shall produce generated_power = MAX_POWER_W * PANEL_EFFICIENCY when solar_illumination = 1.0.

**EPS-004** `[EPS]` `IMPLEMENTED`
BatteryFmu battery_soc shall decrease over time when charge_current is negative.

**EPS-005** `[EPS]` `IMPLEMENTED`
BatteryFmu battery_soc shall increase over time when charge_current is positive.

**EPS-006** `[EPS]` `IMPLEMENTED`
BatteryFmu battery_voltage shall follow a non-linear SoC curve in the range 3.0V to 4.2V.

**EPS-007** `[EPS]` `IMPLEMENTED`
BatteryFmu battery_soc shall never fall below SOC_MIN (0.05) or exceed SOC_MAX (1.0).

**EPS-008** `[EPS]` `IMPLEMENTED`
PcduFmu shall produce positive charge_current when generated_power exceeds load_power.

**EPS-009** `[EPS]` `IMPLEMENTED`
PcduFmu shall produce negative charge_current when load_power exceeds generated_power.

**EPS-010** `[EPS]` `IMPLEMENTED`
PcduFmu bus_voltage shall equal battery_voltage (simplified  -  no active regulation).

**EPS-011** `[EPS]` `IMPLEMENTED`
The integrated EpsFmu shall charge the battery when solar_illumination = 1.0 and load_power = 30W.

**EPS-012** `[EPS]` `IMPLEMENTED`
The integrated EpsFmu shall discharge the battery when solar_illumination = 0.0 and load_power = 30W.

**EPS-013** `[EPS]` `IMPLEMENTED`
The integrated EpsFmu bus_voltage shall remain above 3.0V at all times during normal operation.

**EPS-014** `[EPS]` `IMPLEMENTED`
The decomposed EPS shall charge the battery when solar_illumination = 1.0 and load_power = 30W.

**EPS-015** `[EPS]` `IMPLEMENTED`
The decomposed EPS shall discharge the battery when solar_illumination = 0.0 and load_power = 30W.

**EPS-016** `[EPS]` `IMPLEMENTED`
The decomposed EPS generated_power shall be 0.0 in eclipse and approximately 90W in full sun.

---

## MIL-STD-1553 Bus Requirements [1553]

**1553-001** `[1553]` `IMPLEMENTED`
The platform shall provide a MIL-STD-1553B bus adapter (Mil1553Bus) extending Bus Equipment.

**1553-002** `[1553]` `IMPLEMENTED`
Mil1553Bus shall provide one BC input port (type: MIL1553_BC) and up to 30 RT output ports (type: MIL1553_RT).

**1553-003** `[1553]` `IMPLEMENTED`
Mil1553Bus shall route BC_to_RT messages from ParameterStore to equipment CommandStore according to the subaddress mapping.

**1553-004** `[1553]` `IMPLEMENTED`
Mil1553Bus shall route RT_to_BC messages from equipment ParameterStore to OBC telemetry namespace.

**1553-005** `[1553]` `IMPLEMENTED`
Mil1553Bus shall support broadcast commands (RT address 31) delivered to all connected RTs.

**1553-006** `[1553]` `IMPLEMENTED`
Mil1553Bus shall support dual redundant bus (A/B) with automatic switchover on BUS_ERROR fault.

**1553-007** `[1553]` `IMPLEMENTED`
The Bus fault injection framework shall support: NO_RESPONSE, LATE_RESPONSE, BAD_PARITY, WRONG_WORD_COUNT, BUS_ERROR.

**1553-008** `[1553]` `IMPLEMENTED`
Bus faults shall support time-limited duration (auto-expire) and permanent injection (duration=0.0).

**1553-009** `[1553]` `IMPLEMENTED`
Bus faults shall be injectable via CommandStore using the naming convention: bus.{bus_id}.fault.{target}.{fault_type}.

**1553-010** `[1553]` `IMPLEMENTED`
The OBC Equipment model shall act as 1553 Bus Controller, receiving PUS TC packets and routing commands to RTs. Assigned to M7.

---

## CAN Bus Requirements [CAN]

**CAN-001** `[CAN]` `IMPLEMENTED`
The platform shall provide a CAN 2.0B bus adapter (CanBus) supporting standard 11-bit identifiers (range 0x000–0x7FF) and extended 29-bit identifiers (range 0x00000000–0x1FFFFFFF); identifiers outside the respective range shall raise `ValueError`.

**CAN-002** `[CAN]` `IMPLEMENTED`
CanBus shall route TX messages (direction="tx") from ParameterStore to CommandStore by CAN identifier; RX messages (direction="rx") shall be written to the canonical OBC telemetry parameter `can.{bus_id}.{node_id}.{parameter}`.

**CAN-003** `[CAN]` `IMPLEMENTED`
A BUS_ERROR fault targeting "all" shall put CanBus in bus-off state, suspending all TX and RX message routing for the duration of the fault.

**CAN-004** `[CAN]` `IMPLEMENTED`
NO_RESPONSE and BAD_PARITY faults shall block only the affected node's messages; unaffected nodes shall continue to route normally. Time-limited faults shall auto-expire. Faults shall be injectable via CommandStore using the convention `bus.{bus_id}.fault.{target}.{fault_type}`.

---

## SpaceWire Bus Requirements [SPW]

**SPW-001** `[SPW]` `IMPLEMENTED`
The platform shall provide a SpaceWire bus adapter (SpwBus) with RMAP read and write transaction routing by logical address; logical addresses outside the valid range 32–254 shall raise `ValueError`.

**SPW-002** `[SPW]` `IMPLEMENTED`
SpwBus RMAP write transactions shall route parameter values from ParameterStore to CommandStore for the target node.

**SPW-003** `[SPW]` `IMPLEMENTED`
SpwBus RMAP read transactions shall route node telemetry to the canonical OBC parameter `spw.{bus_id}.{node_id}.{parameter}`.

**SPW-004** `[SPW]` `IMPLEMENTED`
A BUS_ERROR fault targeting a node_id or "all" shall block all RMAP transactions to the affected node(s). Faults shall be injectable via CommandStore using the convention `bus.{bus_id}.fault.{target}.{fault_type}`.

---

## PUS TM/TC Requirements [PUS]

**PUS-001** `[PUS]` `IMPLEMENTED`
The platform shall implement a PUS-C TC packet parser (PusTcParser) compliant with ECSS-E-ST-70-41C.

**PUS-002** `[PUS]` `IMPLEMENTED`
PusTcParser shall validate: packet type (TC=1), data field header flag, PUS version (PUS-C), and CRC-16/CCITT.

**PUS-003** `[PUS]` `IMPLEMENTED`
The platform shall implement a PUS-C TC packet builder (PusTcBuilder) with CRC-16 generation.

**PUS-004** `[PUS]` `IMPLEMENTED`
The platform shall implement a PUS-C TM packet builder (PusTmBuilder) and parser (PusTmParser) with CRC-16.

**PUS-005** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 3 (Housekeeping): HK report structure definition (TC(3,1)), periodic generation enable/disable (TC(3,5/6)), and HK parameter report generation (TM(3,25)). Essential HK reports shall be activated automatically at OBC initialise(). Assigned to M7.

**PUS-006** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 5 (Event Reporting): normal, low, medium, and high severity event reports. Assigned to M7.

**PUS-007** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 17 (Test): are-you-alive TC(17,1) and TM(17,2) response. Assigned to M7.

**PUS-008** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 20 (On-Board Parameter Management): parameter value set TC(20,1) and get TC(20,3)/TM(20,4). Assigned to M7.

**PUS-009** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 1 (Request Verification): acceptance TM(1,1), execution started TM(1,3), completion TM(1,7), failure reports TM(1,2/4/8). Assigned to M7.

**SVF-DEV-162** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 9 (Time Management): TC(9,128) Set OBT shall be accepted by ObcEquipment and OBCEmulatorAdapter. The CUC-4,2 timestamp (4-byte coarse + 2-byte fine) shall be parsed and applied to the OBT counter. ObcEquipment shall also accept OBT sync via the `dhs.obc.time_sync_cmd` IN port (seconds, -1 = idle). Assigned to M37.

**SVF-DEV-163** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 11 (Time-Based Scheduling): TC(11,4) Insert Activity, TC(11,5) Delete Activity, TC(11,6) Delete All, TC(11,17) Enable Schedule, TC(11,18) Disable Schedule. A `TimeBasedScheduler` shall hold a sorted list of `ScheduledActivity` items; on each OBC tick the scheduler shall fire all activities with `time_tag <= obt` by routing them through the normal `receive_tc()` path. `ProcedureContext.schedule_tc()` shall provide a convenience API for test procedures. Assigned to M38.

**SVF-DEV-165** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 19 (Event-Action Service): TC(19,1) Add, TC(19,2) Delete, TC(19,3) Delete All, TC(19,4) Enable, TC(19,5) Disable. An `EventActionService` shall hold one `EventActionDefinition` per event_id (last write wins). When `ObcEquipment._enqueue_tm()` enqueues a TM(5,x) event, matching action TCs shall be collected into a pending list and dispatched at the start of the following `do_step()` tick, enabling fully automated FDIR reaction chains without re-entrant `receive_tc()` calls. Assigned to M40.

**SVF-DEV-164** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 12 (On-Board Monitoring): TC(12,1) Enable, TC(12,2) Disable, TC(12,3) Add/Replace Monitoring Definition, TC(12,4) Delete, TC(12,5) Delete All. An `OnBoardMonitor` shall evaluate each enabled `MonitoringDefinition` on every OBC tick and generate a PUS S5 event report on the first tick a parameter crosses a low or high limit (latching  -  no repeat until recovery). TC(12,3) app_data: 2B param_id, 4B low_limit (IEEE754 float, NaN=none), 4B high_limit, 2B event_id_low, 2B event_id_high, 1B severity. Assigned to M39.

**PUS-010** `[PUS]` `IMPLEMENTED`
The OBC Equipment model shall receive raw PUS TC bytes, parse them using PusTcParser, route commands to equipment via the appropriate bus interface, and generate PUS TM acknowledgement packets. Assigned to M7.

**PUS-011** `[PUS]` `IMPLEMENTED`
The TTC Equipment model shall bridge the ground segment to the OBC via simulated RF link, forwarding TC bytes and exposing TM for observable assertions. Assigned to M7.

**SVF-DEV-166** `[DHS]` `IMPLEMENTED`
The platform shall provide a `DualObcAdapter` that wraps a primary and secondary `HilAdapter` in a dual-OBC topology, presenting a single `HilAdapter` interface to the rest of the system. Assigned to M27.

**SVF-DEV-167** `[DHS]` `IMPLEMENTED`
Each simulation tick, `DualObcAdapter` shall drive only the active OBC via `on_tick()`; the passive OBC shall receive no sensor data or TCs until it becomes active. TC routing and TM draining shall always target the active OBC. Assigned to M27.

**SVF-DEV-168** `[DHS]` `IMPLEMENTED`
`DualObcAdapter` shall support manual failover via `switch_to_primary()` / `switch_to_secondary()`, and shall auto-failover to the other OBC if the active OBC's `is_connected()` returns False after a tick. Assigned to M27.

**SVF-DEV-169** `[DHS]` `IMPLEMENTED`
`OBCEmulatorAdapter` shall support a UART serial transport mode via an optional `serial_port` parameter. When set, the adapter shall open the port at the specified `baud_rate`, start a background reader thread that feeds received bytes into the shared `_rx_q`, and use the same wire protocol v3 framing as pipe and socket modes. The `pyserial` package shall be an optional dependency declared under the `uart` extras group; if not installed, `initialise()` shall raise `ImportError` with a clear installation hint. Assigned to M28.

**SVF-DEV-176** `[DHS]` `IMPLEMENTED`
`OBCEmulatorAdapter._send_tcs()` shall guard against TC burst overflow of the openobsw FreeRTOS TMTC task queue (depth 4, `TC_QUEUE_DEPTH` in openobsw `src/task/tmtc.c`). When the number of TC frames assembled for a single tick exceeds `_FREERTOS_TC_QUEUE_DEPTH`, the adapter shall emit a WARNING-level log message identifying the excess count. No TC frames shall be silently discarded by SVF; the warning exists to alert operators that the OBSW may reject excess frames with TM(1,2) code 0x0008 (queue full; openobsw#152). Assigned to M43.

**SVF-DEV-179** `[DHS]` `IMPLEMENTED`
`OBCEmulatorAdapter` shall parse FreeRTOS diagnostic lines from the obsw_sim stderr stream (pipe mode) and from console UART output (serial mode). On detecting a `vApplicationStackOverflowHook` banner, the adapter shall increment the `svf.obc.freertos.stack_overflow_count` ParameterStore counter and emit a CRITICAL-level log entry naming the affected task. On detecting an IWDG reset banner in the boot sequence, it shall increment `svf.obc.freertos.iwdg_reset_count` and log at ERROR level. Assigned to M43.

**SVF-DEV-170** `[SIM]` `IMPLEMENTED`
The platform shall provide an `OrbitalEnvironment` equipment model that propagates a two-line element set (TLE) using SGP4 each simulation tick, publishing spacecraft position and velocity in ECI (TEME frame) together with geodetic latitude, longitude, and altitude. The `sgp4` package shall be an optional dependency under the `orbital` extras group; if not installed, `initialise()` shall raise `ImportError` with a clear installation hint. Assigned to M42.

**SVF-DEV-171** `[SIM]` `IMPLEMENTED`
`OrbitalEnvironment` shall compute a cylindrical Earth shadow model each tick and publish `orbital.eclipse` (0/1) and `orbital.illumination` (0–1) to ParameterStore, together with `orbital.solar_irradiance` (W/m²) that is zero in eclipse and 1361 W/m² in full sunlight. Assigned to M42.

**SVF-DEV-172** `[SIM]` `IMPLEMENTED`
`OrbitalEnvironment` shall compute the IGRF-13 first-degree tilted-dipole magnetic field at the spacecraft's sub-satellite point each tick and publish `orbital.mag_field_n/e/d` (T, NED frame) for use as truth input to sensor models. The field shall be accurate to within 10 % of full IGRF for LEO orbits; higher-degree IGRF terms are deferred to M43. Assigned to M42.

**SVF-DEV-175** `[SIM]` `DEFERRED`
The SGP4 propagator and IGRF dipole model implemented in Python for M42 shall be migrated into the opensvf-kde C++ FMU so that orbital environment and spacecraft dynamics share a common reference frame and time base. Migration shall preserve the ParameterStore port interface. Assigned to M60.

**SVF-DEV-177** `[SIM]` `IMPLEMENTED`
`SimulationMaster` shall record the wall-clock execution duration of each `_on_tick()` call in a rolling window of the last 100 ticks. The `tick_stats()` method shall return a `TickStats` dataclass exposing `count`, `min_ms`, `max_ms`, `mean_ms`, `p95_ms`, and `p99_ms` fields computed from the window. The method shall return `None` when fewer than two ticks have elapsed. Assigned to M43.

**SVF-DEV-178** `[SIM]` `IMPLEMENTED`
`SimulationMaster` shall support an optional `equipment_tick_timeout` parameter (seconds, default `None`). When set, each `model.on_tick()` call shall be executed in a daemon thread; if the call does not return within the deadline, `EquipmentTimeoutError` shall be raised and routed through the existing `on_tick_error` callback. The recommended deadline for FreeRTOS HIL campaigns is 3.5 s, providing a safety margin below the openobsw STM32H750 hardware IWDG timeout of 4.0 s. Assigned to M43.

---

## Gap-Closure Batch: EUCLID SVF Comparison (2026-07)

The following requirements were identified by comparing opensvf against a real
ESA EUCLID CDMU/AOCS/HGACL SVF validation campaign (TAS-I, 2018). They close
gaps in PUS service coverage, timing/performance validation, long-duration
testing, and post-hoc analysis tooling that the real programme treated as
standing validation activities.

**SVF-DEV-188** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 15 (On-Board Storage and Retrieval): TC(15,1) enable, TC(15,2) disable, TC(15,3) start-by-time-range retrieval, TC(15,9) delete packet store content by time range. `PusService15` (`src/svf/pus/services/s15_storage_retrieval.py`) provides the codec: `store_id(1)` for enable/disable, `store_id(1) | start_time(4 BE) | end_time(4 BE)` for retrieve/delete. `ObcEquipment` holds a `dict[int, PacketStore]` (store_id -> enabled flag + buffered `(obt, packet)` history); every `_enqueue_tm()` call feeds all enabled stores unless explicitly suppressed. Retrieval re-emits the original buffered TM packets (matching real S15 retrieval semantics) and is guarded by a `_packet_store_feed_suppressed` flag so retrieved packets are not silently re-buffered into the same store on repeat retrieval - this exact double-buffering bug was caught by `test_obc_s15_repeated_retrieve_does_not_duplicate` during development. There is no external OBSW reference for this wire format (openobsw does not implement S15) - opensvf defines it. openobsw has deferred S15 because each packet store costs kilobytes of RAM (openobsw#79), so this format is SVF-only until openobsw schedules it. This mirrors the `OBSR-*` test group, one of the most failure-prone areas of the real EUCLID CDMU validation campaign. Assigned to M51.

**SVF-DEV-189** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 23 (File Management): TC(23,1) create file, TC(23,2) delete file, TC(23,3) report file attributes, TM(23,4) file attribute report, backed by an in-memory virtual file table (`dict[str, int]`, name -> size) scoped to `ObcEquipment`. `PusService23` (`src/svf/pus/services/s23_file_management.py`) provides the codec: `name_len(1) | name(...)` for delete/report, plus a `size(4 BE)` field on create declaring the file's reported size (there being no write-data subservice in scope to grow it later). There is no external OBSW reference for this wire format (openobsw does not implement S23) - opensvf defines it. openobsw places S23 out of scope because it has no filesystem (openobsw#79), so this service is SVF-only. Mirrors the real `FILE-A` validation case. Assigned to M51.

**SVF-DEV-190** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 6 (Memory Management): TC(6,2) load, TC(6,5) check (CRC-16/CCITT), TC(6,9) dump, with TM(6,6) dump report, TM(6,10) check success, and TM(6,11) check failure (reporting the actual CRC). `PusService6` (`src/svf/pus/services/s06_memory_management.py`) provides build/parse codecs byte-compatible with the openobsw C reference (`src/pus/s6.c`/`s6.h`): `start_addr(4 BE) | data_len(2 BE) | data` for load, `start_addr(4 BE) | length(2 BE) | mem_id(1) | expected_crc(2 BE)` for check, `start_addr(4 BE) | length(2 BE) | mem_id(1)` for dump. `ObcEquipment` shall hold a fixed-size `bytearray` (`S6_SIMULATED_MEMORY_SIZE`, 4096 B) as a simulated OBC RAM shadow  -  a pure-Python model has no real address space to patch  -  and reject out-of-range load/check/dump requests with a logged warning (no TM emitted, no crash). Mirrors the real `MEMA-*`/`PATCH-*` validation groups. Assigned to M52.

**SVF-DEV-191** `[PUS]` `IMPLEMENTED`
The platform shall implement PUS Service 8 (Function Management): TC(8,1) function_id(2 BE) | args_len(1) | args, dispatched by a mission-configurable `ObcConfig.function_mode_map: dict[int, int]` mapping a function_id to a target OBC mode. `PusService8` (`src/svf/pus/services/s08_function_management.py`) is a byte-compatible generic codec matching the openobsw C reference (`src/pus/s8.c`/`s8.h`); function IDs are mission/OBSW-specific (not a fixed PUS-C enumeration), so the platform does not hardcode any specific mission's function-id semantics  -  a mission wires them via `function_mode_map` (e.g. openobsw's `OBSW_S8_FN_RECOVER_NOMINAL=1`, `OBSW_S8_FN_REQUEST_SAFE=2`). An unmapped function_id is ignored with a logged warning; `ObcEquipment` has no hazardous-command arm/enable gate, matching the real openobsw implementation, which has none either. Assigned to M52.

**SVF-DEV-192** `[PUS]` `DRAFT`
The platform shall implement PUS Service 2 (Device Command Distribution): direct distribution of a command pulse or raw bus word to a named equipment via its bus adapter (MIL-1553, CAN, or SpaceWire), bypassing the higher-level per-equipment TC handlers modelled elsewhere in `ObcEquipment`. Assigned to M53.

**SVF-DEV-193** `[PUS]` `DRAFT`
The platform shall implement PUS Service 14 (Packet Forwarding Control): TC(14,1) enable and TC(14,2) disable forwarding of a named TM packet type/apid to a downlink virtual channel, without altering the packet's own generation logic. Mirrors the real `PFWD-*` validation group. Assigned to M53.

**SVF-DEV-194** `[PRF]` `DRAFT`
The platform shall provide bus utilization metrics for the MIL-STD-1553B, CAN, and SpaceWire models: messages/words transferred per tick and bus occupancy percentage against the configured bus rate, over a rolling window suitable for a "bus loading" figure analogous to the real `HWSW-1553-*-PROFILE-*` bus-profile tests. Assigned to M54.

**SVF-DEV-195** `[PRF]` `DRAFT`
The platform shall extend `SimulationMaster.tick_stats()` (SVF-DEV-177) with a per-equipment breakdown (min/max/mean/p95/p99 `on_tick()` duration per model id), and a coverage-tool report flagging any equipment whose worst observed tick duration exceeds a configurable WCET budget. This gives campaign authors the task-schedulability visibility that real CDMU/AOCS validation treated as a standing "SW Budgets Control" activity (CPU load, WCET, task schedulability). Assigned to M54.

**SVF-DEV-196** `[CAM]` `DRAFT`
The campaign manager shall support long-duration/soak procedures: a `stop_time` extended beyond a single orbit, periodic (not just end-of-run) health-check assertions evaluated at a configurable interval, and early-abort-with-FAIL if a health check fails mid-run. Mirrors the real programme's `MM-SCMLONG` long-duration test and its foreseen "preliminary long duration tests" activity. Assigned to M55.

**SVF-DEV-197** `[ORC]` `DRAFT`
The orchestration layer shall provide a worst-case-scenario harness composing `EquipmentFaultEngine` fault injection, `OnBoardMonitor` FDIR thresholds, and a soak-duration procedure (SVF-DEV-196) into a single reusable scenario type. Mirrors the real programme's foreseen "preliminary worst case scenarios" and "preliminary FDIR tests" activities. Assigned to M55.

**SVF-DEV-198** `[REP]` `DRAFT`
The platform shall provide a `tools/diff_runs.py` utility that compares two `CsvLogger`-produced run outputs (or two campaign JSON reports) column-by-column and flags any parameter whose values diverge beyond a configurable tolerance. Mirrors the real programme's `DiffScripts` tool, used to compare TAS-I-produced test logs against subcontractor-delivered ones. Assigned to M56.

**SVF-DEV-199** `[REP]` `DRAFT`
The platform shall provide a `tools/param_extract.py` utility that extracts a single named parameter's full time series from a `CsvLogger` run file for offline plotting/analysis. Mirrors the real programme's `ParamFinder`/`TmParamExt` tools. Assigned to M56.

**SVF-DEV-200** `[DHS]` `DRAFT`
The platform shall model the wire protocol v3 transport (pipe/socket/UART between `OBCEmulatorAdapter` and the real `obsw_sim` binary) as an explicit, independently fault-injectable link layer, analogous to the "System I/F Line Models" that CNES/Airbus DS/Thales Alenia Space's ISIS standard inserts between the OBC model and equipment models (rather than treating the OBC-equipment interface as an implicit, unmodeled connection). A `WireProtocolLink` component shall sit between `OBCEmulatorAdapter` and the transport, injectable via the same `bus.{bus_id}.fault.{target}.{fault_type}` CommandStore convention already used by the 1553/CAN/SpaceWire bus fault frameworks (1553-007 through 1553-009), supporting at minimum: dropped bytes, corrupted frame bytes (post-length-prefix, pre-checksum where applicable), injected latency/jitter between frames, and forced desync (suppressing the `0xFF` end-of-tick byte). This closes the asymmetry where opensvf's modelled spacecraft buses have a mature fault taxonomy but the SVF-to-OBC HIL link itself has only passive desync *detection* (`_consecutive_desync` in `obc_emulator.py`) and no fault *injection* - the analogue of EUCLID's `HWSW-IO-A/B`/`HWSW-UART-A` link-robustness test group. Assigned to M61.

**SVF-DEV-201** `[LNK]` `DRAFT`
The platform shall provide a `DiscreteLine` model type covering the hard-line electrical interface categories that ISIS (CNES/Airbus DS/Thales Alenia Space) defines between the OBC model and equipment models but that opensvf currently has no equivalent for at all - only packetized buses (1553/CAN/SpaceWire) exist today. At minimum: an analogue monitor line (bounded voltage range, mirroring ISIS `ASM1/2/3`), a bi-level discrete monitor line (`BDM`), a bi-level switch/relay monitor line with OPEN/CLOSED state (`BSM`), a pulse-command line with a configurable minimum pulse width for debounce (mirroring ISIS `HV/LV/HC-HPC`, and the real-world `≥50ms` pulse-width discrimination used by OHB's SARah AIVS), and boolean status/alarm lines (separation strap, umbilical presence, watchdog inhibition). Each `DiscreteLine` instance shall be identified by a line ID rather than requiring one Python class per physical connection, per the design lesson explicitly reported by Terma from building the equivalent ISIS interfaces for EUCLID and MTG (`IHPCLineIF` needing "an ID or pulse line number" to avoid a proliferation of near-identical interfaces). Fault injection shall be at the line level - stuck-high, stuck-low, floating (no signal), and contact bounce/chatter - via the same `bus.{bus_id}.fault.{target}.{fault_type}` CommandStore convention used elsewhere, and shall be distinct from `EquipmentFaultEngine`'s port-level faults (stuck/noise/bias/scale/fail), since a `DiscreteLine` fault represents the interconnect failing, not the equipment's own physics. EUCLID's own SVF used the ISIS pattern this mirrors (confirmed directly: "In the context of the EUCLID SVF the ISIS interfaces are used to connect the ADSN RTS Simulator... to the CDMU Model... and Equipment Models", H.T. Pham et al., "Models Exchange through ISIS and SMP2: From Prototype to Reality"). Assigned to M62.

**SVF-DEV-202** `[SMP]` `IMPLEMENTED`
Every `ISmpModel` lifecycle transition shall be guarded as in ECSS-E-ST-40-07C §5.2.3.1 c-f: `smp_publish()` only from `Created`, `smp_configure()` only from `Publishing`, `smp_connect()` only from `Configured`, and `smp_disconnect()` only from `Connected`. A transition requested from any other state shall raise `SmpStateError` (a `RuntimeError`, the Python counterpart of `InvalidComponentState`) and leave the state unchanged. `Disconnected` shall be final. Assigned to M63.

**SVF-DEV-203** `[SMP]` `IMPLEMENTED`
Generated SMP-style artefacts (`smp/opensvf.smpcat`, `smp/*.smpconf`) shall not claim SMP conformance: they shall use the opensvf namespace `urn:opensvf:smp-aligned:1` rather than an ESA SMP namespace, and their header shall state that they are not valid against the SMDL schemas (`XML/Smdl/Catalogue.xsd`, `XML/Smdl/Configuration.xsd`). Documentation shall describe the model layer as "SMP-aligned", not "SMP compliant" or "SMP portable", until a real SMP runtime bridge exists (M68). Assigned to M63.

**SVF-DEV-204** `[SIM]` `IMPLEMENTED`
A command injected into the `CommandStore` shall be delivered once to every equipment model that declares an IN port of that name, not only to the first model that ticks. `CommandStore.take()` shall accept an optional consumer ID: with one, each distinct consumer receives the command once; without one, the command is consumed once (the behaviour bus adapters rely on). A re-injection shall be delivered again to every consumer. Found when the PCDU never received `eps.solar_array.illumination` because the solar array consumed it first; `aocs.truth.rate_*` (gyroscope and CSS) had the same defect.

**SVF-DEV-205** `[PUS]` `IMPLEMENTED`
The PUS TM parser shall support packets without a Packet Error Control field, which PUS-C leaves to the mission. `PusTmParser(pec=False)` shall skip CRC validation and treat the bytes after the 17-byte header as application data; the default shall remain `pec=True`. `OBCEmulatorAdapter` shall parse with `pec=False` by default, because openobsw emits no PEC; before this, every obsw_sim TM packet failed the CRC check and the adapter's TM queue stayed empty.

**SVF-DEV-206** `[DHS]` `IMPLEMENTED`
The L3 suite shall verify, against the real obsw_sim, that HK TM(3,25) is decoded big-endian: DHS OBC HK (set 3) `obc_obt` advances in seconds since boot, follows the value set by TC(9,128), and AOCS HK (set 4) `bdot_gain` equals the value reported by TC(20,3)/TM(20,2). It shall also verify that every TM packet's secondary-header time (`PusTmPacket.timestamp`) carries OBT whole seconds: a set 3 report's header time equals its `obc_obt`, header times follow TC(9,128), and the S1 reports of that TC carry the time before it (openobsw OBSW-SRS-153). Regression guard for openobsw#82 and opensvf#192.

**SVF-DEV-207** `[DHS]` `IMPLEMENTED`
Every TC that `OBCEmulatorAdapter` generates on its own (S8 mode commands, the S17 watchdog ping, S9 OBT set) shall be a valid PUS-C packet built by `PusTcBuilder`: the adapter's configured APID, a 5-byte secondary header, a running sequence count and a PEC. The hand-built S8 and S17 packets used before (APID 0x001 or PUS-A header, no PEC) were rejected by openobsw with TM(1,2), so mode commands never reached the flight software.

**SVF-DEV-208** `[DHS]` `IMPLEMENTED`
`OBCEmulatorAdapter.receive_tc()` shall be safe to call from any thread: it shall only queue the TC, and the simulation thread shall write queued TCs to the binary at the start of its next tick. Before this, a TC sent from a campaign procedure (or the YAMCS bridge thread) did pipe I/O concurrently with the simulation thread and stalled the simulation permanently.

**SVF-DEV-209** `[CAM]` `IMPLEMENTED`
Campaign procedures shall be able to satisfy openobsw's SAFE-mode TC gate: `ProcedureContext.ensure_nominal()` shall command NOMINAL and wait until the OBC reports NOMINAL, raising `ProcedureError` on timeout. `OBCEmulatorAdapter` shall decode TM(1,2) and TM(1,8) failure codes, log them with names (`S1_FAILURE_CODES`: 0x0002 unknown service, 0x0003 unknown subtype, 0x0004 execution error, 0x0005 bad data, 0x0006 memory address, 0x0007 not allowed in this mode, 0x0008 busy: TC queue full) and publish the last code as `svf.tm.1.2.last_code` / `svf.tm.1.8.last_code`.

**SVF-DEV-210** `[DHS]` `IMPLEMENTED`
`OBCEmulatorAdapter` outputs shall reflect the flight software, not the adapter's own state: `dhs.obc.obt` shall be the OBT from HK set 3 (0 until the first report), `dhs.obc.mode` the mode from HK, and the actuator frame's controller byte (0 = B-dot, 1 = ADCS PD) shall be published as `svf.obc.actuator_controller`. L3 tests and HIL procedures shall assert these, so a mode command that never reaches the flight software fails a test.

**SVF-DEV-211** `[PUS]` `IMPLEMENTED`
opensvf's S11, S12 and S19 TC builders shall produce what openobsw (v0.18 and later) parses, and the L3 suite shall show it against obsw_sim: a TC(11,4) activity is released when OBT reaches its CUC-4,2 tag, TC(11,5) deletes by request ID and a nested S11 TC is rejected (0x0005); a TC(12,3) out-of-limit raises its S5 event once, with the value as a big-endian float; a TC(19,1) definition dispatches its action TC when its event is raised. All three need NOMINAL. Counterpart of OBSW-SRS-280 to 306.

**SVF-DEV-212** `[SYS]` `IMPLEMENTED`
CI shall run the L3 suite (`tests/system`) on every push and pull request against one pinned openobsw release. The pin shall live in `.openobsw-version`, and `scripts/build_obsw_sim.sh` shall build `bin/obsw_sim` from that tag, so CI and a developer machine test the same binary. Verified by the CI `system-test` job.

**SVF-DEV-213** `[CAM]` `IMPLEMENTED`
`ParameterStore.subscribe(name, callback)` shall call the callback on every write of the parameter, in the writer's thread, and return an unsubscribe function. `ParameterMonitor` (`ctx.monitor()`) shall evaluate the current value when created and then every write, instead of polling, so a violation that lasts a single write is recorded and each write is counted once. The polling monitor could miss short violations (and failed CI by missing a 50 ms value) and recorded one stored value many times.

**SVF-DEV-214** `[CAM]` `IMPLEMENTED`
`OBCEmulatorAdapter` shall keep communication-health counters (`LinkHealth`): TM packets received, parsed and dropped (with the reason, logged rather than discarded), TCs sent, accepted (TM(1,1)), completed (TM(1,7)) and rejected per failure code, the mode timeline reported in HK, and ticks without a sync byte. `HilAdapter` shall let observers register TM listeners that see every decoded packet. The campaign runner shall attach the counters to each procedure result (JSON, HTML report, terminal summary) and turn a PASS into a FAIL when any TM was dropped or sync was lost.

**SVF-DEV-215** `[CAM]` `IMPLEMENTED`
The platform shall provide `svf console <spacecraft.yaml>`: run the spacecraft in real time (or `--fast`) and accept operator commands (ping, mode, OBT set, HK enable/disable, S20 get/set, raw TC, wait, expect, status, watch). Every decoded TM packet shall be printed as it arrives, with TC verification reports tied to the TC that caused them by sequence count and failure codes named; `status` shall show the OBC mode, OBT and link health. The same commands shall run from `-c` or `--script`, exiting non-zero when an `expect` is not met. `mission_mysat1/spacecraft_hil.yaml` shall use the pinned `bin/obsw_sim`.

**SVF-DEV-216** `[DHS]` `IMPLEMENTED`
`OBCEmulatorAdapter` shall take its S5 mode hint from the mode-transition events openobsw defines, whatever severity subtype carries them: 0x0002 `safe_mode_entry` (SAFE), 0x0004 `standby_entry` (STANDBY) and 0x0005 `nominal_entry` (NOMINAL). 0x0003 `safe_mode_exit`, which openobsw removed after v0.18 without ever emitting it, shall not change the mode. The hint shall update `dhs.obc.mode` only until the next TM(3,25) set 3 report, which remains the authoritative mode source (SVF-DEV-210) and overrides it; `obc_mode` and the `LinkHealth` mode timeline shall record HK reports only. `checkcons` shall compare the mapping with its own table and, given `--obsw`, with openobsw's `srdb/data/events.yaml`, reporting a removed, renamed or renumbered mode event as an error. The L3 suite shall verify against obsw_sim v0.19 or later that each ground-commanded transition (NOMINAL, STANDBY, SAFE) produces exactly one of these events, without auxiliary data, in the tick of the TC, that the boot mode is not reported, and that HK set 3 then reports the same mode (openobsw OBSW-SRS-190). Before this the adapter keyed NOMINAL on 0x0003 and ignored 0x0004 and 0x0005.

**SVF-DEV-217** `[DHS]` `IMPLEMENTED`
`OBCEmulatorAdapter` shall decode every TM(3,25) housekeeping report with a set layout from the SRDB instead of a hard-coded struct. `SrdbLoader.load_hk_sets()` shall load each set's ID, name and ordered parameters (ParameterStore key, openobsw name, raw type), and `load_bundled_hk_sets()` shall provide the openobsw sets shipped in `src/svf/data/srdb/hk_sets.yaml` (sets 1 to 7). Each parameter shall be decoded big-endian and written raw to the ParameterStore as `dhs.obc.<parameter>` (for example `dhs.obc.obc_temperature` from set 1), so procedures can assert on it. Set 3 shall remain the source of the mode, OBT and the other `dhs.obc.*` OUT ports (SVF-DEV-210) and keep its unqualified `obc_*` keys. A report of a defined set whose length differs from its layout shall not be decoded: it shall be counted in `LinkHealth` (`hk_undecoded`) and make the link unhealthy. A set without a layout shall be logged once. Given `--obsw`, `checkcons` shall compare the layouts with openobsw's `hk_sets.yaml` and `parameters.yaml` (set IDs, names, parameter order and types).

**SVF-DEV-218** `[CAM]` `IMPLEMENTED`
`CampaignReport.to_dict()` shall serialise the events of every procedure step: each step shall carry an `events` list, in the order recorded, of `t` (simulation time), `type` (`TC`, `TM`, `INJECT`, `MONITOR`, `STEP` or `INFO`), `description` and `details` (for example the TC bytes in hex, or null). A step without events shall carry an empty list. The campaign JSON then holds the timeline that until now only the HTML report showed, so an evidence bundle can be built from it without parsing HTML.

**SVF-DEV-219** `[DHS]` `IMPLEMENTED`
`OBCEmulatorAdapter` shall speak wire protocol v4 (openobsw v0.19 and later): the type-0x02 sensor frame shall be the 50-byte `obsw_sensor_frame_t` that ends with `int16_t obc_temperature_raw` and `uint8_t thermal_valid` after `sim_time`. The adapter shall fill them from the simulator-owned OBC thermal input, `dhs.obc_thermal.temperature_raw` (openobsw raw counts, degC = 0.1 * raw - 40, rounded and clamped to int16) and `dhs.obc_thermal.status` (valid above 0.5). Without a thermal input in the ParameterStore `thermal_valid` shall be 0, so openobsw keeps its own `obc_temperature` and TC(20,1) still sets it. The `obc_thermal` equipment model shall produce both ports, a constant nominal value (raw 650, 25 degC) with status 1, so a procedure can raise and clear the value through the equipment fault engine in any OBSW mode without a TC. In pipe mode the adapter shall refuse to start an `obsw_sim` whose start-up banner names a wire protocol it does not support (SVF-DEV-238; openobsw v0.18 prints `type-frame protocol v2`) and shall log a warning when there is no banner. `checkcons` shall check the 50-byte frame size and, given `--obsw`, the new C fields against its mapping table.

**SVF-DEV-220** `[DHS]` `IMPLEMENTED`
In pipe mode `OBCEmulatorAdapter` shall read the `obsw_sim` stderr for the whole run and keep its last 20 lines. Lines containing `FATAL` shall be logged at ERROR, the rest at DEBUG. When a tick ends without the sync byte and the sim has exited, the adapter shall raise at once, without waiting for further ticks, with the exit status and the last stderr lines, and shall record the status in `LinkHealth` (`obsw_exit_status`), which makes the link unhealthy. A sync loss with the sim still running shall carry the last stderr lines in its exception. `LinkHealth.to_dict()` shall include `obsw_exit_status` and `obsw_stderr_tail`, so a sim crash is told apart from telemetry loss in the campaign JSON.

**SVF-DEV-221** `[SYS]` `IMPLEMENTED`
`checkcons` shall read `obsw_sensor_frame_t` and `obsw_actuator_frame_t` from openobsw's `sim/sensor_inject.h` only, the header openobsw generates its ICD from, and shall warn when `--obsw` has no such file, instead of taking the first of openobsw's frame copies found on the filesystem. `checkcons` shall check that `docs/compatibility.yaml` has a row for the `pyproject.toml` version naming the openobsw release in `.openobsw-version`, the adapter's wire protocol version and its sensor frame size, that `.openobsw-version` is a release tag, and that the README compatibility table names the same opensvf version, openobsw release and wire protocol; any difference shall be an error. Given `--obsw` on a git checkout that is not at the pinned tag, it shall warn. `tools/gen_docs.py` shall build the compatibility page from the same values and fail on the same differences.

**SVF-DEV-222** `[SYS]` `IMPLEMENTED`
The documentation shall give a first campaign for integrating a flight software binary in pipe mode (`docs/integrate-obsw.md`), whose `spacecraft.yaml`, campaign YAML and procedure are included from `docs/examples/integrate-obsw/` rather than copied into the page. The L3 suite shall run those files unchanged, with `obsw_sim` from the pinned openobsw release as `bin/my_obsw`, through `CampaignRunner`, and shall require a PASS with every declared requirement covered and no TM dropped, so the example cannot drift from the code.

**SVF-DEV-223** `[SYS]` `IMPLEMENTED`
Every `from svf... import` and `import svf...` line in a documentation page (`docs/`, generated tables excluded) shall import: `tools/gen_docs.py` shall execute each one and fail, naming page and line, when one does not, and CI shall run it on every pull request. Code examples longer than an import list shall be files under `docs/examples/` or sections of mission files, included into the pages by snippets rather than copied, and the unit suite shall run the abstraction-layer examples: the composition root shall complete a simulation, and the `NativeEquipment` factory shall give two instances distinct ports.

**SVF-DEV-224** `[SYS]` `IMPLEMENTED`
`tools/gen_docs.py` shall generate the validation tables of the documentation from the sources instead of hand-kept lists: per test level (`tests/unit`, `tests/integration`, `tests/system`) each test file with its number of test functions (module level, and in classes pytest collects, `*Suite` and `*Tests`) and the requirement IDs of its `requirement` markers (on the function, its class or `pytestmark`); every campaign in `mission_mysat1/campaigns/` with its spacecraft, its procedures' requirements and its declared requirements; and the requirements of `REQUIREMENTS.md` per status with the number that have a test or a `checkcov` known-gap entry.

**SVF-DEV-225** `[DHS]` `IMPLEMENTED`
`OBCEmulatorAdapter` shall count a TC frame whose `0xFF` sync byte does not arrive within its 1 s wait in `LinkHealth` (`tc_syncs_missed`), separately from `desyncs` (ticks without the sensor frame's sync byte), and log it. A missed TC sync shall make the link unhealthy and appear in `problems()`, the summary line, `to_dict()` and the campaign HTML report, so zero desyncs no longer reads as every frame synced when TCs were sent. Before this, the TC frame's sync result was discarded.

**SVF-DEV-226** `[SYS]` `IMPLEMENTED`
The data pack (Architecture Description, Software Validation Specification, Interface Control Document) shall be built from the documentation site pages, not from separate copies: `tools/build_datapack.py` shall concatenate each document's pages (ADD: architecture, abstraction layer, OBC modes; SVS: validation, system tests; ICD: interfaces), expand their snippets including the generated tables, turn admonitions into block quotes, point links between pages at the site of the same version, and fill the version and date into the document metadata (`docs/datapack/<doc>.meta.yaml`); a missing snippet or section shall stop the build. CI shall render the three PDFs with pandoc on every pull request, and the release workflow shall attach them to the GitHub release, with the release version on the title pages and links to that version's site.

**SVF-DEV-227** `[SYS]` `IMPLEMENTED`
The generated equipment reference shall give, for every model in the spacecraft loader registry, the first paragraph of its module description, its status and mode codes (`STATUS_*`, `MODE_*` integer constants) and whether its port names follow the equipment ID, naming the ports that do not (found by building the model under two IDs); and it shall list every bundled hardware profile with its type, description and vendor. It replaces the hand-kept equipment library page.

**SVF-DEV-228** `[DHS]` `IMPLEMENTED`
The MySat-1 spacecraft files and the integrate-obsw example shall name the equipment whose ports `OBCEmulatorAdapter` and the dynamics model use by fixed names with those IDs: magnetometer `mag`, gyroscope `gyro`, star tracker `str1`, magnetorquer `mtq`, reaction wheels `rw1` to `rw3`. `SpacecraftValidator` shall warn (`OBC_ADAPTER_EQUIPMENT_ID`) when a pipe or socket spacecraft has one of these models but no instance with an accepted ID, saying whether the flight software then gets no sensor data or the actuator no command, and (`DYNAMICS_EQUIPMENT_ID`) when a spacecraft with the dynamics model has magnetometers but none named `mag`; `SpacecraftLoader` shall log the same warnings at load. The L3 suite shall show with `mission_mysat1/spacecraft_hil.yaml` that `obsw_sim` commands nonzero magnetorquer dipoles from the magnetometer it receives. Before this, MySat-1 named them `mag1`, `gyro1` and `mtq1`, so `obsw_sim` got zero, invalid sensor fields and three stub-mode procedures failed.

**SVF-DEV-229** `[DHS]` `IMPLEMENTED`
The OBC model used in stub mode (`ObcEquipment`, and `ObcStub` which extends it) shall report an S5 event that openobsw also defines with openobsw's ID and severity: mode transitions as 0x0002 `safe_mode_entry` (HIGH), 0x0004 `standby_entry` and 0x0005 `nominal_entry` (INFO), without auxiliary data, and a watchdog reset as 0x0010 `watchdog_expiry` (HIGH) followed, when not already in SAFE, by the SAFE transition. Events openobsw does not define (the watchdog warning, PAYLOAD entry) shall use the simulator-only range 0xF000 to 0xFFFF. `checkcons` check 8 shall check that the model's mode events match the adapter's S5 mode-event table and that its own events are in that range and, given `--obsw`, that each event it reports under an openobsw name has openobsw's ID and that no openobsw event uses one of its own IDs. Before this the model reported mode *m* as 0x0010 + *m* (0x0010 is openobsw's `watchdog_expiry`) and its watchdog as 0x0001 and 0x0002 (openobsw's `boot_complete` and `safe_mode_entry`).

**SVF-DEV-230** `[MOD]` `IMPLEMENTED`
The dynamics model shall load `SpacecraftDynamics.fmu` from, first match wins: the `fmu` key of its equipment entry in `spacecraft.yaml`, relative to that file (`fmu_path` of `make_kde_equipment` from Python); the file named by the `SVF_DYNAMICS_FMU` environment variable; `models/SpacecraftDynamics.fmu` in a directory above the installed package, then in the working directory. A path given by the key or the variable shall be used alone, without falling back to another FMU. The FMU shall be found when the spacecraft is built, not at the first tick, and a missing FMU shall raise an error that names what was searched and how to give the path. `SpacecraftLoader` shall reject an `fmu` key that names no file or is set on a model that loads no FMU, and `SpacecraftValidator` shall report a dynamics equipment whose FMU would not be found as an error (`DYNAMICS_FMU_NOT_FOUND`). Before this the FMU was only found in a repository checkout or its working directory, so a spacecraft with the dynamics model could not run from `pip install opensvf`.

**SVF-DEV-231** `[SYS]` `IMPLEMENTED`
`mission_mysat1/campaigns/freertos_hil_campaign.yaml` shall run on `mission_mysat1/spacecraft_hil.yaml` (pipe mode, `bin/obsw_sim`), and the L3 suite shall run it unchanged through `CampaignRunner` against `obsw_sim` from the pinned openobsw release, requiring TC-HIL-001 to TC-HIL-003 to PASS with TM parsed and no TM dropped, no desync, no missed TC sync and a healthy link, and TC-HIL-004 to be INCONCLUSIVE (the host sim does not run FreeRTOS). Before this no campaign used `spacecraft_hil.yaml`: the HIL campaign named the stub configuration, where all its procedures are INCONCLUSIVE.

**SVF-DEV-232** `[MOD]` `IMPLEMENTED`
The Python b-dot controller shall apply openobsw's optional first-order high-pass filter to the finite-difference B-dot, y[k] = a (y[k-1] + x[k] - x[k-1]) with a = tau / (tau + dt), before the gain and saturation; tau shall be the factory argument `hpf_tau` (default 0, no filter, the previous law) and the live value `aocs.ctrl.bdot_hpf_tau` (S20 parameter 0x20A3, openobsw `bdot_hpf_tau`). The L3 suite shall feed the Python controller and `obsw_sim` from the pinned openobsw release, in SAFE with its default gain, saturation and tau, the same magnetometer history (float32, covering a slow and a fast tumble and a glitch that saturates the dipoles) and require the dipoles to agree at every tick within 0.1 % plus 1e-5 Am2, and shall show that the comparison fails without the filter.

**SVF-DEV-233** `[SYS]` `IMPLEMENTED`
Every SRDB baseline parameter with a PUS mapping shall have a parameter ID no other SRDB parameter has. A parameter that is an openobsw parameter shall name it in its PUS mapping (`obsw: <name>`, loaded as `PusMapping.obsw`) and have that parameter's ID in openobsw's `srdb/data/parameters.yaml`; any other parameter shall use an ID openobsw does not define. `checkcons` check 11 shall report a duplicate ID as an error and, given `--obsw`, a named parameter that openobsw does not define or numbers differently, and an unnamed parameter on an openobsw ID, as errors. The L3 suite shall show against `obsw_sim` from the pinned openobsw release that TC(20,1) with the SRDB ID of `aocs.ctrl.bdot_max_dipole` sets the b-dot dipole limit (the dipoles saturate at the new value in SAFE) and leaves the ADCS gain Kp unchanged. Before this the dipole limit had 0x20A1, openobsw's `adcs_kp`, and ten more SRDB parameters (`aocs.fdir.*`, `aocs.body.omega_*`, `ttc.sbt.*`) used IDs openobsw gives other parameters.

**SVF-DEV-234** `[MOD]` `IMPLEMENTED`
The reaction wheel model shall output its angular momentum (`aocs.<id>.momentum`, J times the wheel rate) and the torque it took in the tick (`aocs.<id>.torque`, its change of momentum divided by dt, so motor torque, friction and the speed limit are all included). The dynamics model shall read `aocs.rw1.torque`, `aocs.rw2.torque` and `aocs.rw3.torque` as the wheels on the body x, y and z axes and pass the FMU the magnetorquer torque minus the wheel torque, so the momentum the wheels take is the momentum the body loses: with no external torque, I w + h_rw shall stay at zero on every axis to within 1e-9 of the wheel momentum when the models are stepped in the same tick, and to within one tick of wheel momentum through `spacecraft.yaml`. `SpacecraftValidator` shall warn (`DYNAMICS_EQUIPMENT_ID`) when a spacecraft with the dynamics model has a reaction wheel with another ID. The gyroscopic term of the wheel momentum is not applied. Before this the dynamics model took the magnetorquer torque only.

**SVF-DEV-235** `[DHS]` `IMPLEMENTED`
`OBCEmulatorAdapter`'s serial reader shall wait 1 ms after an empty read instead of reading again at once: the port is opened non-blocking, and without the wait the thread spun at full CPU, holding the GIL, whenever the flight software was quiet. The test suite shall fail a test that leaves a thread it started running 1 s after it ends, naming the thread (`tests/conftest.py`). In socket mode `teardown()` shall shut the connection down before closing it, so the reader blocked in `recv()` ends at once instead of outliving the adapter. Before this, `test_initialise_opens_serial_port` left the serial reader spinning on a MagicMock for the rest of the session, which starved later simulation threads (`test_fixture_explicit_fmu_counter` failed at random), grew the mock's call list without bound, and was still running at interpreter shutdown: the suite aborted with `corrupted double-linked list` or `free(): corrupted unsorted chunks`, hung, or was killed (#215).

**SVF-DEV-236** `[ABS]` `IMPLEMENTED`
No DDS entity shall be deleted while a test session runs. With CycloneDDS 11.0.1, deleting participants or their entities mid-session, explicitly or by CycloneDDS's finalizers once nothing references them, corrupts the heap and the process aborts at exit (full suite: untouched 0 of 12 runs; with the participant registry removed 4 of 6; with `DdsSyncProtocol.close()` deleting its entities 1 of 6). `DdsSyncProtocol` shall register its participant with the pytest plugin, which shall hold it until `pytest_sessionfinish`, then release all participants and collect garbage while the interpreter runs. `DdsSyncProtocol.close()` shall only mark the protocol closed, and the participant shall stay usable. Before this `close()` and `pytest_sessionfinish` called `_delete()` without the handle CycloneDDS requires; the TypeError was swallowed, so they deleted nothing while claiming to (#243).

**SVF-DEV-237** `[SYS]` `IMPLEMENTED`
Between releases the openobsw pin may move: when the first row of `docs/compatibility.yaml` is `opensvf: unreleased`, `checkcons` and `tools/gen_docs.py` shall check `.openobsw-version`, the wire protocol version and the sensor frame size against that row instead of the row for the `pyproject.toml` version, which shall still exist; an `unreleased` row that is not the first shall be an error. The compatibility page shall then name the opensvf version as that version and unreleased changes on `main`. The release PR renames the row to the new version.

**SVF-DEV-238** `[DHS]` `IMPLEMENTED`
`OBCEmulatorAdapter` shall accept wire protocols v4 and v5, which differ only in the actuator frame: v5 (openobsw#182) appends the thruster force `thrust_x/y/z` (float32, N, body frame) to the 29-byte v4 frame, 41 bytes in all. In pipe mode it shall record the version the start-up banner names (`wire_protocol`) and refuse any version other than these two. It shall tell the actuator frames apart by length: 29 bytes gives a thruster force of zero, 41 bytes the force sent (`thrust`), and a frame of any other length shall be dropped with a warning. Feeding the force to the dynamics is not part of this requirement (#248). Given `--obsw`, `checkcons` shall accept an `obsw_actuator_frame_t` with all of the thrust fields or none, and report an error when only some are there. `wire_protocol` in `docs/compatibility.yaml` shall be one version or a list, and the row for this checkout and the README table shall name every version the adapter accepts (#249).

**SVF-DEV-239** `[SYS]` `IMPLEMENTED`
The names the OrbitFabric recovery-evidence PoC imports from opensvf shall keep their names, values and call signatures: from `tests/system/test_obsw_alignment.py` `ThermalHarness` (a subclass of `ObswHarness` with `run(ticks)`, `stick(raw)` and the adapter's `_store`), `_s1_failures(packets)`, `DT`, `OBC_TEMPERATURE_PARAM`, `HARD_LIMIT_RAW`, `FAULT_RAW`, `TEMPERATURE_SOFT_LIMIT`, `TEMPERATURE_HARD_LIMIT`, `SAFE_MODE_ENTRY`, `NOMINAL_ENTRY`, `SEVERITY_HIGH`; `MODE_NOMINAL`, `MODE_SAFE`, `NOMINAL_RAW` and `PusService12`. A test shall fail when one is renamed or changes value, and `docs/system-tests.md` shall list them.

---

## Test Orchestration Requirements [ORC]

**SVF-DEV-040** `[ORC]` `IMPLEMENTED`
The test orchestration layer shall be implemented as a pytest plugin registered as a pytest11 entry point.

**SVF-DEV-041** `[ORC]` `IMPLEMENTED`
The plugin shall provide an svf_session fixture that starts a SimulationMaster in a background thread before a test and tears down cleanly after.

**SVF-DEV-042** `[ORC]` `IMPLEMENTED`
The plugin shall provide a stimuli injection API (svf_session.inject()) writing to the CommandStore.

**SVF-DEV-043** `[ORC]` `IMPLEMENTED`
The plugin shall provide an observable assertion API polling the ParameterStore until conditions are met or timeout expires.

**SVF-DEV-044** `[ORC]` `IMPLEMENTED`
The plugin shall map test outcomes to ECSS-compatible verdicts: PASS, FAIL, INCONCLUSIVE, ERROR.

**SVF-DEV-045** `[ORC]` `DEFERRED`
The plugin shall capture a full execution timeline for each test.

**SVF-DEV-046** `[ORC]` `DRAFT`
The orchestration layer shall support parallel test execution via pytest-xdist.

**SVF-DEV-047** `[ORC]` `IMPLEMENTED`
Each test procedure shall be expressible as a standalone Python file with no mandatory inheritance from SVF base classes.

**SVF-DEV-048** `[ORC]` `IMPLEMENTED`
The plugin shall provide an svf_command_schedule mark allowing test procedures to schedule commands at specific simulation times.

**SVF-DEV-131** `[ORC]` `IMPLEMENTED`
The platform shall provide a ParameterMonitor that runs in a background
thread and continuously checks a named ParameterStore entry against a
threshold (less_than or greater_than) throughout a test procedure step.
assert_no_violations() shall raise ProcedureError on any breach.
summary() shall return a MonitorResult with compliance status, violation
list, and min/max observed values.

---

## Campaign Manager Requirements [CAM]

**SVF-DEV-050** `[CAM]` `IMPLEMENTED`
The campaign manager shall accept test campaign definitions expressed in YAML format.

**SVF-DEV-051** `[CAM]` `IMPLEMENTED`
A campaign definition shall specify: campaign ID, model configuration baseline, requirement IDs under verification, and ordered test case references.

**SVF-DEV-052** `[CAM]` `IMPLEMENTED`
The campaign manager shall validate campaign YAML files against a published schema before execution.

**SVF-DEV-053** `[CAM]` `IMPLEMENTED`
The campaign manager shall record the campaign definition file, its SHA-256 hash, and the SVF version.

**SVF-DEV-054** `[CAM]` `IMPLEMENTED`
The campaign manager shall support per-test-case timeout configuration.

**SVF-DEV-055** `[CAM]` `DEFERRED`
The campaign manager shall support conditional test execution.

**SVF-DEV-121** `[CAM]` `IMPLEMENTED`
The platform shall provide a CampaignRunner that loads Procedure subclasses
from Python files declared in a campaign YAML, instantiates a spacecraft
per the campaign's spacecraft.yaml, runs each Procedure against it, and
returns a CampaignReport with per-procedure verdicts, pass/fail counts,
total duration, and a to_dict() method for serialisation.
 
**SVF-DEV-122** `[CAM]` `IMPLEMENTED`
The platform shall provide a generate_html_report() function that renders
a CampaignReport to a self-contained HTML file using Jinja2. The report
shall include: campaign metadata, summary statistics, per-procedure verdict
cards, per-step event timelines (TC/TM/INJECT/MONITOR events), and seed
information for deterministic replay. No CDN dependencies.

---

## Model Authoring Requirements [MOD]

**SVF-DEV-060** `[MOD]` `IMPLEMENTED`
The platform shall support FMUs authored in Python using the pythonfmu library.

**SVF-DEV-061** `[MOD]` `DRAFT`
The platform shall support FMUs authored in C or C++.

**SVF-DEV-062** `[MOD]` `DRAFT`
The platform shall provide a Python decorator API for FMU authoring.

**SVF-DEV-063** `[MOD]` `IMPLEMENTED`
The platform shall provide an integrated EPS FMU as the first reference spacecraft model.

**SVF-DEV-064** `[MOD]` `DEFERRED`
The platform shall provide an SMP2 model importer. Assigned to M8.

**SVF-DEV-065** `[MOD]` `IMPLEMENTED`
The integrated EPS FMU shall expose: solar_illumination, load_power (inputs); bus_voltage, battery_soc, battery_voltage, generated_power, charge_current (outputs).

**SVF-DEV-066** `[MOD]` `IMPLEMENTED`
The EPS shall be decomposed into three separate FMUs (SolarArray, Battery, PCDU) connected via WiringMap.

---

## Reporting & Traceability Requirements [REP]

**SVF-DEV-070** `[REP]` `IMPLEMENTED`
The platform shall produce JUnit XML test result reports natively from pytest.

**SVF-DEV-071** `[REP]` `IMPLEMENTED`
The platform shall produce structured test records aligned with ECSS-E-ST-10-02C.

**SVF-DEV-072** `[REP]` `IMPLEMENTED`
Each test case shall declare the requirement IDs it verifies via @pytest.mark.requirement() markers.

**SVF-DEV-073** `[REP]` `IMPLEMENTED`
The reporting layer shall generate a requirements traceability matrix mapping requirement IDs to test cases and verdicts.

**SVF-DEV-074** `[REP]` `IMPLEMENTED`
All reports shall include campaign ID, model baseline, SVF version, and execution timestamp.

**SVF-DEV-075** `[REP]` `IMPLEMENTED`
The platform shall produce a self-contained HTML report after each campaign run.

**SVF-DEV-076** `[REP]` `DEFERRED`
The platform shall provide a DOORS NG export adapter. Assigned to M10.

**SVF-DEV-077** `[REP]` `DEFERRED`
The platform shall provide a Jama Connect export adapter. Assigned to M10.

---

## System & Infrastructure Requirements [SYS]

**SVF-DEV-080** `[SYS]` `IMPLEMENTED`
The SVF core shall be packaged as a pip-installable Python package using pyproject.toml.

**SVF-DEV-081** `[SYS]` `IMPLEMENTED`
The platform shall support Linux (Ubuntu 22.04 LTS and above) as the primary execution environment.

**SVF-DEV-082** `[SYS]` `DRAFT`
The platform shall support macOS (Monterey and above).

**SVF-DEV-083** `[SYS]` `DRAFT`
The platform shall support Windows 10 and above as a best-effort environment.

**SVF-DEV-084** `[SYS]` `DRAFT`
Each simulation run shall be executable inside a Docker container.

**SVF-DEV-085** `[SYS]` `DRAFT`
The build system for mixed Python/C components shall use CMake with scikit-build-core.

**SVF-DEV-086** `[SYS]` `DRAFT`
FMU binary artefacts shall be managed in Git with Git LFS.

**SVF-DEV-087** `[SYS]` `IMPLEMENTED`
The SVF codebase shall maintain minimum 80% test coverage on orchestration and campaign manager layers.

**SVF-DEV-088** `[SYS]` `IMPLEMENTED`
The platform shall expose a public Python API with type annotations compatible with mypy strict mode.

**SVF-DEV-089** `[SYS]` `DEFERRED`
The platform shall support soft real-time execution on RT_PREEMPT patched Linux. Assigned to M9.

**SVF-DEV-100** `[SYS]` `IMPLEMENTED`
The platform shall support running obsw_sim binaries cross-compiled for
AArch64 (ZynqMP Cortex-A53) on x86_64 hosts via QEMU user-mode emulation
(qemu-aarch64). The OBCEmulatorAdapter shall auto-detect the binary
architecture via `file` and prepend the QEMU prefix transparently. The
wire protocol shall be identical to the native x86_64 case.
 
**SVF-DEV-101** `[SYS]` `IMPLEMENTED`
The platform shall support connecting OBCEmulatorAdapter to an OBSW
running inside Renode ZynqMP emulation via a TCP socket (socket mode).
The adapter shall connect to a Renode UART terminal exposed as a TCP
server and exchange the same wire protocol frames as in pipe mode.
 
**SVF-DEV-110** `[SYS]` `IMPLEMENTED`
The platform shall provide a SpacecraftLoader that instantiates a complete
SimulationMaster from a single YAML spacecraft configuration file. The YAML
shall declare: obsw transport mode (pipe/socket/stub), equipment list with
hardware profiles, wiring (auto or explicit overrides), and simulation
parameters (dt, stop_time, seed, realtime). This is the zero-Python entry
point.

**SVF-DEV-130** `[SYS]` `IMPLEMENTED`
The platform shall bundle hardware profiles in a directory shipped with
the opensvf package (mission_mysat1/hardware_profiles/ or srdb/hardware/).
Profile search order shall be: (1) bundled directory, (2) obsw-srdb
package if installed, (3) explicit hardware_dir argument. opensvf shall
function without obsw-srdb installed.
 
**SVF-DEV-132** `[EQP]` `IMPLEMENTED`
The platform shall provide an EquipmentFaultEngine that intercepts
NativeEquipment.read_port() and write_port() to inject standardised
faults without modifying model physics code. Supported fault modes:
stuck (fixed value), noise (Gaussian), bias (constant offset), scale
(multiplicative factor), fail (zero output). Faults shall have an
optional duration after which they expire automatically. Fault injection
shall be deterministic when seeded.

**SVF-DEV-133** `[GND]` `IMPLEMENTED`
The platform shall provide a YamcsBridge that connects a running SVF simulation to a YAMCS ground station instance. The bridge shall expose a TCP server on port 10015 for TM downlink and a UDP server on port 10025 for TC uplink.

**SVF-DEV-134** `[GND]` `IMPLEMENTED`
The YamcsBridge shall forward raw PUS TM packets from the OBC emulator to YAMCS in real time over the TM TCP connection.

**SVF-DEV-135** `[GND]` `IMPLEMENTED`
The YamcsBridge shall receive PUS TC packets from YAMCS via UDP and queue them for delivery to the OBC emulator on the next simulation tick.

**SVF-DEV-136** `[GND]` `IMPLEMENTED`
The platform shall provide a generate_xtce.py tool that auto-generates an XTCE mission database from the SRDB. The generated XTCE shall define a PUS_Packet abstract base container with RestrictionCriteria on all child containers so each TM service/subservice is correctly identified in the YAMCS packet viewer.

**SVF-DEV-137** `[GND]` `IMPLEMENTED`
The platform shall provide start-yamcs.sh and stop-yamcs.sh scripts that download YAMCS 5.12.6, write the instance configuration, and start/stop the YAMCS server on port 8090.

**SVF-DEV-138** `[GND]` `IMPLEMENTED`
The YAMCS instance configuration shall use PusPacketPreprocessor with useLocalGenerationTime=true so TM packets are timestamped with reception time rather than the PUS secondary header time field.

---

## AOCS Equipment Model Requirements [MOD]

**SVF-DEV-139** `[MOD]` `IMPLEMENTED`
The CSS model shall output a normalised illumination value in [0, 1] when sun-facing and 0.0 when the sun vector is behind the panel or the unit is powered off.

**SVF-DEV-140** `[MOD]` `IMPLEMENTED`
The gyroscope model shall output angular rate equal to the true rate plus additive Gaussian noise when powered, and 0.0 when powered off. Bias shall accumulate over time.

**SVF-DEV-141** `[MOD]` `IMPLEMENTED`
The magnetometer model shall output the true magnetic field vector plus additive Gaussian noise when powered, and 0.0 on all axes when powered off.

**SVF-DEV-142** `[MOD]` `IMPLEMENTED`
The magnetorquer model shall accept a dipole moment command and output a magnetic torque proportional to the dipole command cross the local magnetic field vector. Output shall be 0.0 when powered off.

**SVF-DEV-143** `[MOD]` `IMPLEMENTED`
The reaction wheel model shall integrate angular momentum from torque commands, saturate at maximum speed, and report the current speed. Speed shall be independent across multiple instances.

**SVF-DEV-144** `[MOD]` `IMPLEMENTED`
The star tracker model shall output a valid quaternion within acquisition time when powered and sun-exclusion constraints are met, and output a no-fix flag during acquisition or when the sun is in the exclusion zone.

**SVF-DEV-145** `[MOD]` `IMPLEMENTED`
The b-dot controller model shall output a dipole moment command proportional to the negative time-derivative of the magnetic field measurement, implementing the b-dot detumbling law.

**SVF-DEV-146** `[MOD]` `IMPLEMENTED`
The thermal model shall increase panel temperature when the solar illumination input is non-zero (sun-facing heating), and decrease panel temperature when illumination is zero (eclipse cooling), converging towards the respective equilibrium temperature.

**SVF-DEV-147** `[MOD]` `IMPLEMENTED`
The thermal model shall add equipment dissipation power to the cavity temperature node, raising cavity temperature proportionally to the sum of active equipment dissipation.

**SVF-DEV-148** `[MOD]` `IMPLEMENTED`
The thermal model shall maintain the radiator panel temperature strictly below the sun-facing panel temperature during steady-state illumination, reflecting the radiator's cooler thermal environment.

**SVF-DEV-149** `[SIM]` `IMPLEMENTED`
The OBT parameter file loader shall parse a tab/space-delimited file with three columns (OBT, PARAM_NAME, VALUE); blank lines and lines beginning with `#` shall be ignored; lines with wrong column count or non-numeric OBT/VALUE shall raise `ValueError` with the offending line number.

**SVF-DEV-150** `[SIM]` `IMPLEMENTED`
`SimulationMaster` shall accept an `ObtParamFile` and, on each simulation tick, inject all entries whose OBT is less than or equal to the current simulation time into the `CommandStore`, with each entry injected exactly once in OBT-ascending order.

**SVF-DEV-151** `[SIM]` `IMPLEMENTED`
The spacecraft configuration loader shall accept `simulation.obt_init_file` as a path (resolved relative to the spacecraft YAML directory) and load it as an `ObtParamFile` passed to `SimulationMaster`.

**SVF-DEV-152** `[CFG]` `IMPLEMENTED`
The spacecraft pre-flight validator (`SpacecraftValidator`) shall detect and report duplicate equipment IDs, wiring overrides that reference undefined equipment, and OBT parameter init file problems (missing file, parse errors)  -  all without instantiating DDS, models, or a tick source.

**SVF-DEV-153** `[CFG]` `IMPLEMENTED`
The spacecraft pre-flight validator shall detect bus address conflicts within each declared bus: duplicate CAN message IDs (CAN 2.0B), duplicate SpaceWire logical addresses, and duplicate MIL-STD-1553 RT/SA pairs.

**SVF-DEV-154** `[TOOLS]` `IMPLEMENTED`
The SRDB consistency checker (`checkcons`) shall verify that every OUT port declared by a NativeEquipment model factory has a corresponding `ParameterDefinition` in the SRDB baseline. Ports absent from the SRDB and not listed in `KNOWN_NAMESPACE_GAPS` shall be reported as errors. SRDB TM parameters with no model OUT port shall be reported as warnings. `checkcons` shall exit non-zero when it reports an error, also when run through `tools/srdb_consistency_check.py`, which the `checkcons` alias uses.

**SVF-DEV-155** `[TOOLS]` `IMPLEMENTED`
The requirement coverage checker (`checkcov`) shall include a fidelity section reporting the F1–F4 fidelity level for each equipment model and the count of TM parameters with and without a `CalibrationCurve`. Models with F2 fidelity and uncalibrated TM parameters shall be flagged as F2→F3 upgrade candidates. Models where a `CalibrationCurve` exists in the SRDB but the declared fidelity level is F1 or F2 shall cause `checkcov` to exit non-zero as an inconsistency error.

**SVF-DEV-156** `[SIM]` `IMPLEMENTED`
`SimulationMaster` shall wrap each equipment `tick()` failure as an `EquipmentTickError` carrying `equipment_id`, `obt`, `cause`, and a structured `context` dict. An `on_tick_error` callback (default: re-raise as `SimulationError`) allows L3/L4 harnesses to choose record-and-continue behaviour without modifying `SimulationMaster`.

**SVF-DEV-157** `[CAM]` `IMPLEMENTED`
The campaign runner shall track `INCONCLUSIVE` verdicts separately from `PASS`, `FAIL`, and `ERROR`. A `Procedure` subclass may raise `ProcedureInconclusiveError` to produce an `INCONCLUSIVE` result. `CampaignReport` shall expose `n_inconclusive` and include the count in `to_dict()` and the HTML report summary.

**SVF-DEV-158** `[CAM]` `IMPLEMENTED`
A campaign YAML may declare a `requirements:` list of mission requirement IDs. `CampaignRunner` shall track which declared requirements have no covering procedure and expose them via `CampaignReport.uncovered_requirements`. The HTML report shall show each declared requirement's status as COVERED, FAILED, INCONCLUSIVE, or UNCOVERED.


**GAP-014** `[SYS]` `IMPLEMENTED`
The platform shall provide a `svf` command-line entrypoint (registered
as a console_scripts entry point in pyproject.toml) with the following
subcommands: `run <spacecraft.yaml>` (run a simulation), `validate
<spacecraft.yaml>` (fast pre-flight check, no DDS), `campaign
<campaign.yaml>` (run a test campaign), `campaign --report` (run and
generate an HTML report), `profiles` (list available hardware profiles),
`check <spacecraft.yaml>` (full config load without running).

---
 
## Power Conditioning and Distribution Unit Requirements [PCDU]
 
**PCDU-001** `[PCDU]` `IMPLEMENTED`
The PCDU model shall support per-channel load switching via 8 independent
Latching Current Limiters (LCLs). Each LCL shall accept an enable command
and report its status independently.
 
**PCDU-002** `[PCDU]` `IMPLEMENTED`
The PCDU model shall implement a simplified Maximum Power Point Tracking
(MPPT) efficiency curve. The efficiency shall peak at a nominal
illumination level and degrade towards zero and full illumination extremes.
 
**PCDU-003** `[PCDU]` `IMPLEMENTED`
The PCDU model shall implement Under-Voltage Lock-Out (UVLO) protection.
When battery voltage falls below the UVLO threshold (3.1 V), all LCL
loads shall be disconnected to protect the battery from deep discharge.
 
**PCDU-004** `[PCDU]` `IMPLEMENTED`
The PCDU model shall compute power balance each tick: effective solar
power (solar_power × MPPT_efficiency) minus total LCL load equals net
power; charge current shall be derived from net power and battery voltage,
clamped to ±MAX_CHARGE_CURRENT.
 
**PCDU-005** `[PCDU]` `IMPLEMENTED`
The PCDU model shall publish the power bus voltage `eps.bus.voltage`. The
bus is an unregulated battery bus: it shall equal the battery voltage while
loads are connected and drop to 0 V when UVLO disconnects them.
 
---

## Traceability Index

| Requirement ID | Area | Status | Milestone | Verified By |
|---|---|---|---|---|
| SVF-DEV-001 | SIM | IMPLEMENTED | M1 | test_fmu_equipment_initialises |
| SVF-DEV-002 | SIM | IMPLEMENTED | M1 | test_simulation_master_with_fmu |
| SVF-DEV-003 | SIM | DRAFT |  -  |  -  |
| SVF-DEV-004 | SIM | IMPLEMENTED | M4.5 | test_wiring_propagates_values |
| SVF-DEV-004b | SIM | DEFERRED | M8 |  -  |
| SVF-DEV-005 | SIM | IMPLEMENTED | M1 | test_csv_logger_creates_file |
| SVF-DEV-006 | SIM | IMPLEMENTED | M1 | test_simulation_master_context_manager |
| SVF-DEV-007 | SIM | IMPLEMENTED | M1 | test_fmu_equipment_missing_fmu |
| SVF-DEV-008 | SIM | DEFERRED |  -  |  -  |
| SVF-DEV-009 | ABS | IMPLEMENTED | M2 | test_simulation_master_runs |
| SVF-DEV-010 | ABS | IMPLEMENTED | M2 | test_lockstep_single_fmu |
| SVF-DEV-011 | ABS | IMPLEMENTED | M2 | test_lockstep_sync_timeout |
| SVF-DEV-012 | ABS | IMPLEMENTED | M2 | test_lockstep_multiple_models |
| SVF-DEV-013 | ABS | IMPLEMENTED | M2 | test_native_equipment_step |
| SVF-DEV-014 | ABS | IMPLEMENTED | M3 | test_fmu_equipment_on_tick_writes_store |
| SVF-DEV-015 | ABS | IMPLEMENTED | M2 | test_native_equipment_step |
| SVF-DEV-016 | ABS | IMPLEMENTED | M2 | test_simulation_master_runs |
| SVF-DEV-017 | ABS | DEFERRED | M9 |  -  |
| SVF-DEV-018 | ABS | DEFERRED | M9 |  -  |
| SVF-DEV-020 | BUS | IMPLEMENTED | M2 | test_lockstep_single_fmu |
| SVF-DEV-021 | BUS | IMPLEMENTED | M2 | test_lockstep_single_fmu |
| SVF-DEV-022 | BUS | IMPLEMENTED | M2 | test_lockstep_single_fmu |
| SVF-DEV-023 | BUS | IMPLEMENTED | M2 | test_lockstep_single_fmu |
| SVF-DEV-024 | BUS | SUPERSEDED |  -  | SVF-DEV-031 |
| SVF-DEV-025 | BUS | DEFERRED |  -  |  -  |
| SVF-DEV-026 | BUS | IMPLEMENTED | M2 | test_lockstep_multiple_models |
| SVF-DEV-027 | BUS | DEFERRED |  -  |  -  |
| SVF-DEV-028 | BUS | IMPLEMENTED | M2 | test_lockstep_single_fmu |
| SVF-DEV-029 | BUS | DEFERRED | M10 |  -  |
| SVF-DEV-030 | BUS | DEFERRED | M10 |  -  |
| SVF-DEV-031 | BUS | IMPLEMENTED | M3 | test_parameter_store_populated_after_run |
| SVF-DEV-032 | BUS | IMPLEMENTED | M3 | test_write_and_read |
| SVF-DEV-033 | BUS | IMPLEMENTED | M3 | test_late_reader_sees_value |
| SVF-DEV-034 | BUS | DEFERRED | M10 |  -  |
| SVF-DEV-035 | BUS | IMPLEMENTED | M3 | test_inject_and_take |
| SVF-DEV-036 | BUS | IMPLEMENTED | M3 | test_take_is_atomic |
| SVF-DEV-037 | BUS | IMPLEMENTED | M7 | test_tc_pus_005_full_chain_ground_to_rw |
| SVF-DEV-038 | BUS | IMPLEMENTED | M6 | test_tc_1553_001_rw_speed_increases_when_commanded |
| SVF-DEV-090 | SDB | IMPLEMENTED | M3.5 | test_srdb_definitions |
| SVF-DEV-091 | SDB | IMPLEMENTED | M3.5 | test_load_all_baselines |
| SVF-DEV-092 | SDB | IMPLEMENTED | M3.5 | test_load_baseline |
| SVF-DEV-093 | SDB | IMPLEMENTED | M3.5 | test_mission_override_description |
| SVF-DEV-094 | SDB | IMPLEMENTED | M3.5 | test_parameter_store_range_violation_warns |
| SVF-DEV-095 | SDB | IMPLEMENTED | M3.5 | test_command_store_tm_inject_warns |
| SVF-DEV-096 | SDB | IMPLEMENTED | M31 | test_srdb_calibration |
| SVF-DEV-097 | SDB | DEFERRED | M10 |  -  |
| SVF-DEV-098 | SDB | DEFERRED | M10 |  -  |
| EQP-001 | EQP | IMPLEMENTED | M3.6 | test_equipment_construction |
| EQP-002 | EQP | IMPLEMENTED | M3.6 | test_write_port_to_in_raises |
| EQP-003 | EQP | IMPLEMENTED | M3.6 | test_read_port_unknown_raises |
| EQP-004 | EQP | IMPLEMENTED | M3.6 | test_receive_into_out_port_raises |
| EQP-005 | EQP | IMPLEMENTED | M3.6 | test_source_to_sink_wiring |
| EQP-006 | EQP | IMPLEMENTED | M3.6 | test_fmu_equipment_on_tick_writes_store |
| EQP-007 | EQP | IMPLEMENTED | M3.6 | test_parameter_map_translates_port_names |
| EQP-008 | EQP | IMPLEMENTED | M3.6 | test_fmu_equipment_ports_declared |
| EQP-009 | EQP | IMPLEMENTED | M3.6 | test_fmu_equipment_step |
| EQP-010 | EQP | IMPLEMENTED | M3.6 | test_native_equipment_step |
| EQP-011 | EQP | IMPLEMENTED | M3.6 | test_port_default_value_is_zero |
| EQP-012 | EQP | IMPLEMENTED | M3.6 | test_teardown_safe_without_initialise |
| EPS-001 | EPS | IMPLEMENTED | M3.6 | test_solar_power_proportional_to_illumination |
| EPS-002 | EPS | IMPLEMENTED | M3.6 | test_solar_zero_power_in_eclipse |
| EPS-003 | EPS | IMPLEMENTED | M3.6 | test_solar_full_power_in_sunlight |
| EPS-004 | EPS | IMPLEMENTED | M3.6 | test_battery_soc_decreases_when_discharging |
| EPS-005 | EPS | IMPLEMENTED | M3.6 | test_battery_soc_increases_when_charging |
| EPS-006 | EPS | IMPLEMENTED | M3.6 | test_battery_voltage_within_lion_range |
| EPS-007 | EPS | IMPLEMENTED | M3.6 | test_battery_soc_clamped_at_min |
| EPS-008 | EPS | IMPLEMENTED | M3.6 | test_pcdu_positive_current_when_generation_exceeds_load |
| EPS-009 | EPS | IMPLEMENTED | M3.6 | test_pcdu_negative_current_when_load_exceeds_generation |
| EPS-010 | EPS | IMPLEMENTED | M3.6 | test_pcdu_bus_voltage_equals_battery_voltage |
| EPS-011 | EPS | IMPLEMENTED | M4 | test_tc_pwr_001_battery_charges_in_sunlight |
| EPS-012 | EPS | IMPLEMENTED | M4 | test_tc_pwr_002_battery_discharges_in_eclipse |
| EPS-013 | EPS | IMPLEMENTED | M4 | test_tc_pwr_002_battery_discharges_in_eclipse |
| EPS-014 | EPS | IMPLEMENTED | M4.5 | test_decomposed_eps_charges_in_sunlight |
| EPS-015 | EPS | IMPLEMENTED | M4.5 | test_decomposed_eps_discharges_in_eclipse |
| EPS-016 | EPS | IMPLEMENTED | M4.5 | test_decomposed_eps_charges_in_sunlight |
| 1553-001 | 1553 | IMPLEMENTED | M6 | test_bus_declares_correct_ports |
| 1553-002 | 1553 | IMPLEMENTED | M6 | test_bus_declares_correct_ports |
| 1553-003 | 1553 | IMPLEMENTED | M6 | test_bc_to_rt_routes_parameter |
| 1553-004 | 1553 | IMPLEMENTED | M6 | test_rt_to_bc_routes_telemetry |
| 1553-005 | 1553 | IMPLEMENTED | M6 | test_broadcast_mapping_reaches_all_rts |
| 1553-006 | 1553 | IMPLEMENTED | M6 | test_bus_error_triggers_switchover |
| 1553-007 | 1553 | IMPLEMENTED | M6 | test_fault_is_active_immediately |
| 1553-008 | 1553 | IMPLEMENTED | M6 | test_fault_expires_after_duration |
| 1553-009 | 1553 | IMPLEMENTED | M6 | test_fault_injected_via_command_store |
| 1553-010 | 1553 | IMPLEMENTED | M7 | test_tc_pus_005_full_chain_ground_to_rw |
| PUS-001 | PUS | IMPLEMENTED | M7 | test_build_and_parse_roundtrip |
| PUS-002 | PUS | IMPLEMENTED | M7 | test_invalid_crc_raises |
| PUS-003 | PUS | IMPLEMENTED | M7 | test_crc_is_appended |
| PUS-004 | PUS | IMPLEMENTED | M7 | test_build_and_parse_roundtrip (TM) |
| PUS-005 | PUS | IMPLEMENTED | M7 | test_s3_define_and_generate_report |
| PUS-006 | PUS | IMPLEMENTED | M7 | test_s5_informative_event |
| PUS-007 | PUS | IMPLEMENTED | M7 | test_tc_pus_001_are_you_alive |
| PUS-008 | PUS | IMPLEMENTED | M7 | test_tc_pus_002_s20_set_rw_torque |
| PUS-009 | PUS | IMPLEMENTED | M7 | test_tc_pus_004_invalid_crc_rejected |
| PUS-010 | PUS | IMPLEMENTED | M7 | test_tc_pus_005_full_chain_ground_to_rw |
| PUS-011 | PUS | IMPLEMENTED | M7 | test_ttc_are_you_alive_roundtrip |
| SVF-DEV-040 | ORC | IMPLEMENTED | M3 | test_fixture_default_fmu |
| SVF-DEV-041 | ORC | IMPLEMENTED | M3 | test_fixture_default_fmu |
| SVF-DEV-042 | ORC | IMPLEMENTED | M3 | test_fixture_inject_command |
| SVF-DEV-043 | ORC | IMPLEMENTED | M3 | test_observe_reaches |
| SVF-DEV-044 | ORC | IMPLEMENTED | M3 | test_verdict_pass |
| SVF-DEV-045 | ORC | DEFERRED |  -  |  -  |
| SVF-DEV-046 | ORC | DRAFT |  -  |  -  |
| SVF-DEV-047 | ORC | IMPLEMENTED | M3 | test_fixture_default_fmu |
| SVF-DEV-048 | ORC | IMPLEMENTED | M4.5 | test_tc_pwr_003_charging_in_sunlight |
| SVF-DEV-050 | CAM | IMPLEMENTED | M5 | test_load_valid_campaign |
| SVF-DEV-051 | CAM | IMPLEMENTED | M5 | test_test_cases_ordered |
| SVF-DEV-052 | CAM | IMPLEMENTED | M5 | test_missing_required_field_raises |
| SVF-DEV-053 | CAM | IMPLEMENTED | M5 | test_file_hash_recorded |
| SVF-DEV-054 | CAM | IMPLEMENTED | M5 | test_overall_verdict_pass_when_all_pass |
| SVF-DEV-055 | CAM | DEFERRED |  -  |  -  |
| SVF-DEV-060 | MOD | IMPLEMENTED | M1 | validate_fmpy.py |
| SVF-DEV-061 | MOD | DRAFT |  -  |  -  |
| SVF-DEV-062 | MOD | DRAFT |  -  |  -  |
| SVF-DEV-063 | MOD | IMPLEMENTED | M4 | test_tc_pwr_001 |
| SVF-DEV-064 | MOD | DEFERRED | M8 |  -  |
| SVF-DEV-065 | MOD | IMPLEMENTED | M4 | test_tc_pwr_001 |
| SVF-DEV-066 | MOD | IMPLEMENTED | M4.5 | test_decomposed_eps_charges_in_sunlight |
| SVF-DEV-070 | REP | IMPLEMENTED | M5 | results/test_results.xml |
| SVF-DEV-071 | REP | IMPLEMENTED | M5 | test_report_contains_verdicts |
| SVF-DEV-072 | REP | IMPLEMENTED | M3.6 | traceability.txt |
| SVF-DEV-073 | REP | IMPLEMENTED | M3.6 | traceability.txt |
| SVF-DEV-074 | REP | IMPLEMENTED | M5 | test_report_contains_metadata |
| SVF-DEV-075 | REP | IMPLEMENTED | M5 | test_report_generated |
| SVF-DEV-076 | REP | DEFERRED | M10 |  -  |
| SVF-DEV-077 | REP | DEFERRED | M10 |  -  |
| SVF-DEV-080 | SYS | IMPLEMENTED | M1 | CI pipeline |
| SVF-DEV-081 | SYS | IMPLEMENTED | M1 | CI pipeline (ubuntu-latest) |
| SVF-DEV-082 | SYS | DRAFT |  -  |  -  |
| SVF-DEV-083 | SYS | DRAFT |  -  |  -  |
| SVF-DEV-084 | SYS | DRAFT |  -  |  -  |
| SVF-DEV-085 | SYS | DRAFT |  -  |  -  |
| SVF-DEV-086 | SYS | DRAFT |  -  |  -  |
| SVF-DEV-087 | SYS | IMPLEMENTED | M1 | CI pipeline (pytest) |
| SVF-DEV-088 | SYS | IMPLEMENTED | M1 | CI pipeline (mypy) |
| SVF-DEV-089 | SYS | DEFERRED | M9 |  -  |
| PCDU-001      | PCDU | IMPLEMENTED | M9  | test_pcdu_lcl_switching         |
| PCDU-002      | PCDU | IMPLEMENTED | M9  | test_pcdu_mppt_efficiency        |
| PCDU-003      | PCDU | IMPLEMENTED | M9  | test_pcdu_uvlo_disconnects_loads  |
| PCDU-004      | PCDU | IMPLEMENTED | M9  | test_pcdu_power_balance          |
| PCDU-005      | PCDU | IMPLEMENTED |  -  | test_pcdu_bus_voltage_follows_battery |
| SVF-DEV-100   | SYS  | IMPLEMENTED | M24 | test_aarch64_starts_and_prints_version |
| SVF-DEV-101   | SYS  | IMPLEMENTED | M24 | test_renode_zynqmp_ping_pong     |
| SVF-DEV-110   | SYS  | IMPLEMENTED | M19 | test_spacecraft_loader           |
| SVF-DEV-120   | SIM  | IMPLEMENTED | M24 | test_monte_carlo_runs            |
| SVF-DEV-121   | CAM  | IMPLEMENTED | M20 | test_campaign_runs_all_procedures |
| SVF-DEV-122   | CAM  | IMPLEMENTED | M21 | test_generates_html_file         |
| SVF-DEV-130   | SYS  | IMPLEMENTED | M16 | test_load_hardware_profile       |
| SVF-DEV-131   | ORC  | IMPLEMENTED | M23 | test_compliant_when_no_violations |
| SVF-DEV-132   | EQP  | IMPLEMENTED | M23 | test_stuck_fault_returns_fixed_value |
| SVF-DEV-133   | GND  | IMPLEMENTED | M25 | test_bridge_accepts_yamcs_tm_connection |
| SVF-DEV-134   | GND  | IMPLEMENTED | M25 | test_bridge_sends_tm_to_yamcs |
| SVF-DEV-135   | GND  | IMPLEMENTED | M25 | test_bridge_receives_tc_from_yamcs |
| SVF-DEV-136   | GND  | IMPLEMENTED | M25 | test_xtce_generation |
| SVF-DEV-137   | GND  | IMPLEMENTED | M25 | test_yamcs_start_stop |
| SVF-DEV-138   | GND  | IMPLEMENTED | M25 | test_bridge_receives_tc_from_yamcs |
| SVF-DEV-139   | MOD  | IMPLEMENTED | M26 | test_css_illumination_facing_sun |
| SVF-DEV-140   | MOD  | IMPLEMENTED | M26 | test_gyro_rate_output_with_noise |
| SVF-DEV-141   | MOD  | IMPLEMENTED | M26 | test_magnetometer_powered_and_off |
| SVF-DEV-142   | MOD  | IMPLEMENTED | M26 | test_magnetorquer_torque_output |
| SVF-DEV-143   | MOD  | IMPLEMENTED | M26 | test_rw_speed_integration |
| SVF-DEV-144   | MOD  | IMPLEMENTED | M26 | test_star_tracker_acquires_fix |
| SVF-DEV-145   | MOD  | IMPLEMENTED | M26 | test_bdot_dipole_output |
| SVF-DEV-146   | MOD  | IMPLEMENTED | M26 | test_sun_facing_panel_heats_up |
| SVF-DEV-147   | MOD  | IMPLEMENTED | M26 | test_equipment_dissipation_heats_internal |
| SVF-DEV-148   | MOD  | IMPLEMENTED | M26 | test_radiator_panel_cooler_than_sun_panel |
| SVF-DEV-149   | SIM  | IMPLEMENTED | M29 | test_obt_parse_happy_path |
| SVF-DEV-150   | SIM  | IMPLEMENTED | M29 | test_simulation_master_injects_obt_entries_at_correct_time |
| SVF-DEV-151   | SIM  | IMPLEMENTED | M29 | test_obt_parse_happy_path |
| SVF-DEV-152   | CFG  | IMPLEMENTED | M32 | test_clean_config_no_issues |
| SVF-DEV-153   | CFG  | IMPLEMENTED | M32 | test_can_duplicate_id_raises_error |
| SVF-DEV-154   | TOOLS| IMPLEMENTED | M33 | test_check_srdb_namespace_passes_on_current_codebase |
| SVF-DEV-155   | TOOLS| IMPLEMENTED | M34 | test_fidelity_report_returns_true_on_clean_srdb |
| SVF-DEV-156   | SIM  | IMPLEMENTED | M35 | test_default_handler_reraises_as_simulation_error |
| SVF-DEV-157   | CAM  | IMPLEMENTED | M36 | test_inconclusive_counted |
| SVF-DEV-158   | CAM  | IMPLEMENTED | M36 | test_declared_requirements_uncovered |
| SVF-DEV-159   | BUS  | IMPLEMENTED | M38 | test_get_tm_queue_returns_and_drains_parsed_packet |
| SVF-DEV-160   | BUS  | IMPLEMENTED | M38 | test_on_s3_25_updates_hk_ports |
| SVF-DEV-161   | BUS  | IMPLEMENTED | M38 | test_consecutive_desync_raises_after_max_desync |
| SVF-DEV-162   | PUS  | IMPLEMENTED | M37 | test_s9_build_and_parse_roundtrip |
| SVF-DEV-163   | PUS  | IMPLEMENTED | M38 | test_scheduler_due_returns_tc_at_correct_obt |
| SVF-DEV-164   | PUS  | IMPLEMENTED | M39 | test_monitor_high_limit_fires_once_on_entry |
| SVF-DEV-165   | PUS  | IMPLEMENTED | M40 | test_obc_tc_19_1_registers_reaction_fired_next_tick |
| SVF-DEV-018   | ABS  | IMPLEMENTED | M41 | test_shm_sync_drives_simulation_master |
| SVF-DEV-166   | DHS  | IMPLEMENTED | M27 | test_dual_obc_is_hil_adapter |
| SVF-DEV-167   | DHS  | IMPLEMENTED | M27 | test_dual_obc_only_active_obc_is_ticked |
| SVF-DEV-168   | DHS  | IMPLEMENTED | M27 | test_dual_obc_auto_failover_when_primary_disconnects |
| SVF-DEV-169   | DHS  | IMPLEMENTED | M28 | test_initialise_opens_serial_port |
| SVF-DEV-170   | SIM  | IMPLEMENTED | M42 | test_orbital_tick_publishes_all_ports |
| SVF-DEV-171   | SIM  | IMPLEMENTED | M42 | test_orbital_tick_eclipse_zero_irradiance |
| SVF-DEV-172   | SIM  | IMPLEMENTED | M42 | test_dipole_field_magnitude_leo |
| SVF-DEV-175   | SIM  | DEFERRED    | M48 |  -  |
| SVF-DEV-176   | DHS  | IMPLEMENTED | M43 | test_tc_burst_warns_at_freertos_queue_depth |
| SVF-DEV-177   | SIM  | IMPLEMENTED | M43 | test_tick_stats_returns_rolling_window_metrics |
| SVF-DEV-178   | SIM  | IMPLEMENTED | M43 | test_equipment_timeout_raises_equipment_timeout_error |
| SVF-DEV-179   | DHS  | IMPLEMENTED | M43 | test_stack_overflow_diagnostic_increments_counter |
| SVF-DEV-180   | SDB  | BASELINED   | M43 | test_freertos_parameter_namespace_reserved |
| SVF-DEV-181   | SIM  | BASELINED   | M49 | test_rigid_body_detumbling_convergence |
| SVF-DEV-182   | SMP  | BASELINED   | M50 | test_smp_state_enum_has_required_values |
| SVF-DEV-183   | SMP  | BASELINED   | M50 | test_publish_builds_field_catalogue |
| SVF-DEV-184   | SMP  | BASELINED   | M50 | test_field_count_matches_srdb |
| SVF-DEV-185   | SMP  | BASELINED   | M50 | test_checksmp_passes_with_current_smpcat |
| SVF-DEV-186   | SMP  | BASELINED   | M50 | test_implements_ismp_model[magnetometer] |
| SVF-DEV-187   | SMP  | BASELINED   | M50 | test_smp_lifecycle_transparent_to_native_output |
| SVF-DEV-188   | PUS  | IMPLEMENTED | M51 | test_obc_s15_repeated_retrieve_does_not_duplicate |
| SVF-DEV-189   | PUS  | IMPLEMENTED | M51 | test_obc_s23_create_then_report_attributes |
| SVF-DEV-190   | PUS  | IMPLEMENTED | M52 | test_obc_s6_check_failure_reports_actual_crc |
| SVF-DEV-191   | PUS  | IMPLEMENTED | M52 | test_obc_s8_perform_triggers_mode_transition |
| SVF-DEV-192   | PUS  | DRAFT       |  -  |  -  |
| SVF-DEV-193   | PUS  | DRAFT       |  -  |  -  |
| SVF-DEV-194   | PRF  | DRAFT       |  -  |  -  |
| SVF-DEV-195   | PRF  | DRAFT       |  -  |  -  |
| SVF-DEV-196   | CAM  | DRAFT       |  -  |  -  |
| SVF-DEV-197   | ORC  | DRAFT       |  -  |  -  |
| SVF-DEV-198   | REP  | DRAFT       |  -  |  -  |
| SVF-DEV-199   | REP  | DRAFT       |  -  |  -  |
| SVF-DEV-200   | DHS  | DRAFT       |  -  |  -  |
| SVF-DEV-201   | LNK  | DRAFT       |  -  |  -  |
| SVF-DEV-202   | SMP  | IMPLEMENTED | M63 | test_publish_twice_is_rejected |
| SVF-DEV-203   | SMP  | IMPLEMENTED | M63 | test_catalogue_does_not_use_esa_namespace |
| SVF-DEV-204   | SIM  | IMPLEMENTED |  -  | test_each_consumer_receives_shared_command_once |
| SVF-DEV-205   | PUS  | IMPLEMENTED |  -  | test_adapter_queues_parsed_obsw_tm |
| SVF-DEV-206   | DHS  | IMPLEMENTED |  -  | test_hk_obt_follows_tc9_128 |
| SVF-DEV-207   | DHS  | IMPLEMENTED |  -  | test_adapter_tcs_are_valid_pus_c |
| SVF-DEV-208   | DHS  | IMPLEMENTED |  -  | test_receive_tc_from_another_thread_only_queues |
| SVF-DEV-209   | CAM  | IMPLEMENTED |  -  | test_safe_gate_rejects_s20_set_until_nominal |
| SVF-DEV-210   | DHS  | IMPLEMENTED |  -  | test_nominal_mode_adcs_controller_activates |
| SVF-DEV-211   | PUS  | IMPLEMENTED |  -  | test_s19_event_dispatches_action_tc |
| SVF-DEV-212   | SYS  | IMPLEMENTED |  -  | CI system-test job |
| SVF-DEV-213   | CAM  | IMPLEMENTED |  -  | test_single_write_violation_is_caught |
| SVF-DEV-214   | CAM  | IMPLEMENTED |  -  | test_pass_on_an_unhealthy_link_becomes_fail |
| SVF-DEV-215   | CAM  | IMPLEMENTED |  -  | test_console_script_session_against_obsw_sim |
| SVF-DEV-216   | DHS  | IMPLEMENTED |  -  | test_hk_set3_overrides_a_contradicting_event |
| SVF-DEV-217   | DHS  | IMPLEMENTED |  -  | test_hk_set1_obc_temperature_follows_tc20_1 |
| SVF-DEV-218   | CAM  | IMPLEMENTED |  -  | test_to_dict_serialises_step_events_in_order |
| SVF-DEV-219   | DHS  | IMPLEMENTED |  -  | test_thermal_fault_commands_safe_and_clearance_is_observable_in_safe |
| SVF-DEV-220   | DHS  | IMPLEMENTED |  -  | test_sim_exit_raises_with_status_and_stderr |
| SVF-DEV-221   | SYS  | IMPLEMENTED |  -  | test_compatibility_row_disagreeing_with_pin_is_an_error |
| SVF-DEV-222   | SYS  | IMPLEMENTED |  -  | test_integrate_obsw_example_campaign_passes |
| SVF-DEV-223   | SYS  | IMPLEMENTED |  -  | test_abstraction_layer_composition_root_runs |
| SVF-DEV-224   | SYS  | IMPLEMENTED |  -  | test_validation_tables_count_tests_and_requirements |
| SVF-DEV-225   | DHS  | IMPLEMENTED |  -  | test_missed_tc_sync_makes_the_link_unhealthy |
| SVF-DEV-226   | SYS  | IMPLEMENTED |  -  | test_snippets_expand_files_and_sections_with_indentation |
| SVF-DEV-227   | SYS  | IMPLEMENTED |  -  | test_equipment_page_states_which_ports_follow_the_equipment_id |
| SVF-DEV-228   | DHS  | IMPLEMENTED |  -  | test_renamed_sensors_and_actuators_warn_in_pipe_mode |
| SVF-DEV-229   | DHS  | IMPLEMENTED |  -  | test_watchdog_reset_reports_expiry_then_safe_entry |
| SVF-DEV-230   | MOD  | IMPLEMENTED |  -  | test_spacecraft_fmu_runs_without_a_checkout |
| SVF-DEV-231   | SYS  | IMPLEMENTED |  -  | test_mysat1_hil_campaign_runs_on_obsw_sim |
| SVF-DEV-232   | MOD  | IMPLEMENTED |  -  | test_python_bdot_matches_obsw_bdot_tick_by_tick |
| SVF-DEV-233   | SYS  | IMPLEMENTED |  -  | test_dipole_limit_on_adcs_kp_is_an_error |
| SVF-DEV-234   | MOD  | IMPLEMENTED |  -  | test_wheel_momentum_is_taken_from_the_body |
| SVF-DEV-235   | DHS  | IMPLEMENTED |  -  | test_idle_serial_reader_does_not_spin |
| SVF-DEV-236   | ABS  | IMPLEMENTED |  -  | test_close_deletes_nothing_and_the_participant_stays_usable |
| SVF-DEV-237   | SYS  | IMPLEMENTED |  -  | test_unreleased_row_carries_the_moved_pin |
| SVF-DEV-238   | DHS  | IMPLEMENTED |  -  | test_supported_banner_is_accepted_and_recorded |
| SVF-DEV-239   | SYS  | IMPLEMENTED |  -  | test_poc_constants_keep_their_names_and_values |
| CAN-001       | CAN  | IMPLEMENTED | M30 | test_extended_id_out_of_range_raises |
| CAN-002       | CAN  | IMPLEMENTED | M30 | test_tx_message_routed_to_command_store |
| CAN-003       | CAN  | IMPLEMENTED | M30 | test_bus_error_fault_causes_bus_off |
| CAN-004       | CAN  | IMPLEMENTED | M30 | test_fault_injected_via_command_store |
| SPW-001       | SPW  | IMPLEMENTED | M30 | test_logical_address_below_minimum_raises |
| SPW-002       | SPW  | IMPLEMENTED | M30 | test_rmap_write_routes_to_command_store |
| SPW-003       | SPW  | IMPLEMENTED | M30 | test_rmap_read_routes_to_canonical_telemetry |
| SPW-004       | SPW  | IMPLEMENTED | M30 | test_fault_injected_via_command_store |
| GAP-014       | SYS  | IMPLEMENTED | M19 | test_check_valid_config_returns_zero |