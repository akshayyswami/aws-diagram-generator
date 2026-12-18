# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added (M2: layout and the .drawio writer)

- `aws-diagram-generator draw PATH [-o FILE.drawio] [--layout auto|dot|grid] [--svg] [--png] [--account] [--region]`: draws a template as an uncompressed draw.io file with AWS icons by stencil name, nested frames, plain-text labels, arrows, and a legend of folded and not-checked items. Exit 1 if the template is refused, 3 if something asked for was not produced. The output must end in `.drawio`, so a template is never overwritten.
- Layout: Graphviz `dot` when it is installed, and a pure-Python nested grid otherwise. The fallback is written into the legend as `not checked: layout-engine`. `--layout dot` refuses to fall back.
- `--svg` and `--png` export through the draw.io desktop app when it is found. Without it the `.drawio` file is still written and the run says `not checked: draw.io not found`.
- A scorer that reads only the `.drawio` file (`evals/harness/drawfile.py`): refuses any DOCTYPE in any encoding, checks the structure (ids, parents, edge ends, geometry, children inside their frame), and counts overlaps and crossings in exact arithmetic.
- The layout bake-off (`make bakeoff`): the grid, Graphviz dot and elkjs, each in two directions, on the 10 dev stacks, with the rule that picks the winner written as code. Recorded in `evals/baseline/layout-bakeoff.json`. Result: dot 0 overlaps and 8 crossings, elkjs 9, the grid 53, byte-identical over three hash seeds.
- `evals/measure.py` draws the dev stacks with the grid on every run, reads the recorded bake-off, fails if the record is stale, and re-draws the winner when the installed Graphviz is the recorded version. New figures in the README: boxes, arrows, overlaps and crossings.
- `scripts/check-drawio-shapes.py`: checks every icon name in `core/shapes.py` against an installed draw.io (39 of 39 found).

### Changed

- The `Current milestone` line in `CLAUDE.md` now says M3, and the README status says the diagram is drawn.

### Added (M1: parser, IR and containment)

- `core/`: a CloudFormation and SAM parser (JSON and YAML, short and long forms of the intrinsic functions) that refuses oversized, too deep, aliased, duplicate-key and unsafe-tag input; an IR with every resource drawn, generic or folded and an `unaccounted` count; the placement rule (lowest frame holding all of a resource's subnets); arrows from `Ref`, `Fn::GetAtt`, `Fn::Sub`, event source mappings, SAM events, security group rules and listeners; external markers for `Fn::ImportValue`; and cycle reports. Every "not checked" reason is data in the IR.
- `aws-diagram-generator ir PATH [--account] [--region] [--output]`: prints the IR as canonical JSON and exits 1 if the template is refused. Account and region frames are off unless given.
- `docs/labelling.md`: the written rule that the labels and the code both follow, with a test that compares its tables with the catalogue in the code.
- 15 public stacks (10 dev, 5 held out) with labels, sources, licence and checksums. The held-out files are frozen in `evals/heldout.SHA256SUMS`.
- `evals/measure.py` now runs all 20 planted faults, scores the dev stacks and checks the frozen files. It fails on a missed fault, a missing fixture, an unknown key in `expect`, a changed held-out file, a resource that is neither drawn, generic nor folded, or a figure below its floor. Result: 20 of 20 faults pass, 105 of 105 labelled dev resources are in the right frames, 0 unaccounted.
- A test that fails on any network access while a template is read.

### Changed

- `pyyaml` is a runtime dependency now. It was a dev dependency in M0.
- The hostile-input fault now also names `too-many-resources`, and every template in its folder must be refused.
- The `fn-sub` fault used `$${Literal}` as the escape. The escape in CloudFormation is `${!Literal}`. The fixture, the fault text and the spec are fixed, and the correction is in `docs/DECISIONS.md`.

### Added (M0)

- M0: project scaffold (CLI with a `version` command, skill folder and plugin manifest, CI, pre-commit, writing check).
- `docs/SPEC.md`: scope, the number, labels, milestones, GitHub description and topics.
- `evals/faults.yaml`: 20 planted faults in 10 two-sided pairs, with a test that every must_catch has a partner.
- `evals/measure.py`: reads the faults and the label files, checks their shape and prints one JSON object. It says plainly that nothing is measured yet.
- `docs/DECISIONS.md`: the decisions behind the plan.
