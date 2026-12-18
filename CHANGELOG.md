# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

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
