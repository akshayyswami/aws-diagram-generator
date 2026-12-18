# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- M0: project scaffold (CLI with a `version` command, skill folder and plugin manifest, CI, pre-commit, writing check).
- `docs/SPEC.md`: scope, the number, labels, milestones, GitHub description and topics.
- `evals/faults.yaml`: 20 planted faults in 10 two-sided pairs, with a test that every must_catch has a partner.
- `evals/measure.py`: reads the faults and the label files, checks their shape and prints one JSON object. It says plainly that nothing is measured yet.
- `docs/DECISIONS.md`: the decisions behind the plan.
