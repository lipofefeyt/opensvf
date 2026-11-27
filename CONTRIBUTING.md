# Contributing to OpenSVF

Thank you for your interest in OpenSVF. This page covers the development
setup, the rules every change follows, and how to add the common kinds of
contribution. The [documentation site](https://opensvf.readthedocs.io/)
explains the architecture; this page links it rather than repeating it.

## Development setup

```bash
git clone https://github.com/lipofefeyt/opensvf
cd opensvf
pip install -e ".[dev,orbital]"
source scripts/activate.sh      # optional: dev aliases (regen-xtce, yamcs-start, ...)
```

`testosvf`, `checkosvf`, `checkcov`, `checkcons` and `checksmp` are
installed as commands by the package. The dev container (`.devcontainer/`)
mounts `openobsw` and `opensvf-kde` as sibling workspaces under
`/workspace/`.

## Rules

- **mypy strict** over `src/` must be clean (`checkosvf`). `tools/` is not
  type-checked.
- **No test without a requirement.** Every test carries
  `@pytest.mark.requirement("ID")` with an ID from `REQUIREMENTS.md`;
  `checkcons` check 5 rejects unknown IDs, and `checkcov` fails when a
  BASELINED or IMPLEMENTED requirement has no test.
- **SRDB canonical names** for every parameter: `domain.subsystem.parameter`
  (`aocs.mag.field_x`). Never invent ad-hoc names.
- **pytest classes** are collected only when named `*Suite` or `*Tests`; a
  class named `TestFoo` is silently ignored.
- **No em-dashes** (U+2014) anywhere: use ` - ` in code, docs, YAML and
  commit messages.
- **Conventional commits**: `feat:`, `fix:`, `refactor:`, `docs:`, `chore:`,
  with `Implements: SVF-DEV-xxx` in the body.

## Before a pull request

```bash
checkosvf && testosvf && checkcov && checkcons
bash scripts/build_obsw_sim.sh && pytest tests/system    # L3, against the pinned openobsw
```

When the change touches the docs, the SRDB or the XTCE:

```bash
pip install -r docs/requirements.txt
python tools/gen_docs.py && mkdocs build --strict
```

CI runs all of this on every pull request, plus a link check and the data
pack PDFs. `checkcov` reads the traceability file of the last pytest run, so
run it right after `testosvf`.

## Adding a requirement

1. Add it to `REQUIREMENTS.md` with its ID, area and status, and a row in
   the traceability index at the end of the file.
2. Implement it, with `Implements: <ID>` in the module or function docstring
   where it lives.
3. Write the test with `@pytest.mark.requirement("<ID>")`.
4. Run `checkcov` and `checkcons`.

## Adding an equipment model

Equipment models are `NativeEquipment` factories: a step function and its
ports, written inside a factory so the port names follow `equipment_id`.
The [abstraction layer](https://opensvf.readthedocs.io/en/latest/abstraction-layer/)
page has a complete, tested example; `src/svf/models/` has the reference
models. An FMI 2.0 co-simulation FMU can be wrapped with `FmuEquipment`
instead.

1. Write the factory under `src/svf/models/<domain>/`.
2. Register it in `_MODEL_REGISTRY` (`src/svf/config/spacecraft.py`) to make
   it usable from `spacecraft.yaml`.
3. Add every OUT port to `srdb/baseline/<domain>.yaml`; `checkcons` check 7
   fails on an OUT port missing from the baseline, and check 4 on a sensor
   port the OBSW reads that no model produces.
4. Give it a fidelity level in `EQUIPMENT_FIDELITY` (`src/svf/tools/checkcov.py`).
5. Add requirements and L1 tests.

The [equipment](https://opensvf.readthedocs.io/en/latest/equipment/) page is
generated from the registry, so the new model appears there.

## Writing tests and procedures

- **L1 and L2 pytest tests** use the `svf_session` fixture and the
  `svf_*` marks of the pytest plugin; see the
  [pytest plugin](https://opensvf.readthedocs.io/en/latest/plugin/) page.
- **Campaign procedures** subclass `Procedure` and run with
  `svf campaign`; [Integrate your flight software](https://opensvf.readthedocs.io/en/latest/integrate-obsw/#a-first-campaign)
  has a complete example that CI runs, and `mission_mysat1/procedures/` has
  more.
- **Tests against the real flight software** (L3) must prove something
  about the flight software, not about opensvf's view of it. The rules are on
  the [system tests](https://opensvf.readthedocs.io/en/latest/system-tests/#writing-a-system-test)
  page: assert on what the OBSW reported, show the check can fail (and say in
  the commit message what you mutated), wait in simulation time, check the
  link health, drive the exchange by hand first.

## Branches and commits

`main` is always green and tagged for releases. Work on `feat/...`,
`fix/...` or `docs/...` branches.

```text
feat(area): short description

Longer explanation if needed.

Implements: SVF-DEV-xxx
```

Milestones are committed as `feat(subsystem): description (Mxx)`, followed by
a separate `chore(release): bump version to X.Y.Z` commit and an annotated
tag; pushing the tag publishes to PyPI and creates the GitHub release with
the data pack.

## Questions

Open an issue on GitHub and label it: `type: feature`, `type: bug`,
`type: docs` or `type: spike`.
