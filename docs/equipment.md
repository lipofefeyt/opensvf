# Equipment reference

Every model the spacecraft loader knows (`model:` in a spacecraft YAML):
what it models, its ports, its codes, its fidelity level, and the hardware
profiles that parameterise it. The tables are generated at every
documentation build, by building each model with its defaults; the fidelity
levels come from the table `checkcov` checks against the SRDB. "Not
declared" means the model has no entry in that table yet.

How a model is written is on the [abstraction layer](abstraction-layer.md#nativeequipment)
page; the steps to add one are in
[CONTRIBUTING](https://github.com/lipofefeyt/opensvf/blob/main/CONTRIBUTING.md#adding-an-equipment-model).

## Models

--8<-- "docs/_gen/equipment-summary.md"

## Port names

Ports carry SRDB canonical names, `<domain>.<subsystem>.<signal>`. For a
model that takes an equipment ID, the subsystem part is the ID, so two
instances get distinct ports: a reaction wheel built as `rw_pitch` has
`aocs.rw_pitch.speed`. Each model below says which of its ports follow the
ID; shared inputs such as `aocs.truth.*` do not. Models without an
equipment ID (dynamics, PCDU, S-band transponder, thermal) have fixed names.

Wiring connects an OUT port to the IN port with the same name, so the
equipment IDs decide what is connected:

- the dynamics model writes the true field as `aocs.mag.true_*`, which only
  a magnetometer with ID `mag` reads;
- the OBC adapter fills the sensor frame from `aocs.mag.*`, `aocs.gyro.*`
  and `aocs.str1.*`, and writes the actuator frame to `aocs.mtq.*` and
  `aocs.rw1` to `aocs.rw3` (see the [ICD](icd.md#sensor-frame-sources)), so
  the equipment that exchanges data with flight software needs those IDs.

`svf validate`, and loading a spacecraft, warn when a pipe or socket
spacecraft names these models otherwise, or when a magnetometer next to the
dynamics model is not `mag`. MySat-1 uses these IDs.

## Hardware profiles

A hardware profile sets a model's physical constants (noise, limits,
timings) from the `params` of a YAML file. `hardware_profile: <name>` in
`spacecraft.yaml` loads a bundled profile; a factory called from Python also
takes `hardware_dir=`, searched first. The bundled profiles (`svf profiles`
lists them):

--8<-- "docs/_gen/hardware-profiles.md"

## Fidelity

| Level | Name | Means | Checked against |
|---|---|---|---|
| F1 | Functional | Correct ports and directions; fixed values or pass-through | The port contract |
| F2 | Behavioural | Dynamics structure: noise, bias, saturation, hardware profiles | Domain physics |
| F3 | High fidelity | Nonlinear effects, coupling, calibrated raw-to-engineering conversion | Heritage data or a benchmark |
| F4 | Validated | Parameters from acceptance tests or hardware-in-the-loop runs | Hardware test data |

A TM parameter in the SRDB can carry a calibration curve: a polynomial
(`type: polynomial`, `coefficients`) or a table (`type: table`,
`table: [[raw, eng], ...]`, at least two breakpoints):

```yaml
aocs.mag.field_x:
  # ...
  calibration:
    type: polynomial
    coefficients: [0.0, 4.882813e-7]    # raw counts -> T
```

A model with calibrated parameters must be declared F3 or higher;
`checkcov`, and this page's build, fail otherwise.

--8<-- "docs/_gen/fidelity.md"

## Ports

Port names are shown for the default equipment ID.

--8<-- "docs/_gen/equipment-ports.md"
