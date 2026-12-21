# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.2] - 2026-12-21

### Added

- Two recorded end-to-end runs of the skill in Claude Code: `skill-evals/first-e2e.json` (the skill as released in 0.1.1: 2 runs, none passed all six checks, because the finder script was not run and the answer did not use the summary line's words) and `skill-evals/last-e2e.json` (after the change below: 2 runs, 1 passed all six). `measure.py` reads both, the README states them with eval markers, and CI checks that the latest is for the current description.
- A terminal GIF in the README (`docs/img/demo.gif`, rendered from `docs/demo.tape` with vhs): the command on the demo stack, then a refusal that writes no file.

### Changed

- The README Troubleshooting table lists `not checked: implicit-resource`, which the first SAM template of the 0.1.2 own-data run showed (a function with an `Api` event and no declared API). The code was already in `docs/labelling.md`.
- CI and the release workflow use `astral-sh/setup-uv` 10.4.2 (was 10.3.3), pinned by commit.
- The skill: step 1 runs the finder script first even when there is one template and Glob or Grep would find it, and step 4 copies the summary line exactly as printed. The description is unchanged.

### Fixed

- `evals/run_skill_e2e.py` judged a finder call with a single-quoted path as a command that was not allowed, although the skill asks for single-quoted paths, and it let a call with an unbalanced quote through. It now reads the command the way a shell does.
- The README and `docs/SPEC.md` said the two marketplace install lines were not run. They were run on 2026-12-18 as `claude plugin marketplace add` and `claude plugin install` in a throwaway config folder, against 0.1.0. Both now say that, and that they have not been typed as `/plugin` commands in a session.

## [0.1.1] - 2026-12-19

### Fixed

- The README links to `docs/` files with full https addresses. On the PyPI page of 0.1.0 the seven relative links did not open. A test fails when a README link is relative.
- The README no longer says that 0.1.0 is "prepared and not published".
- A subnet and an availability zone of one VPC with the same name are refused with `frame-name-clash`. A chain of frame names could not tell them apart, so one of the two was drawn as the other (the zone frame of `Select [0, GetAZs]` is `Az0`, so a subnet with the ID `Az0` and no resolvable zone was enough). The refusal is blank like every other one, with a fixed text that holds nothing from the template. Keying frames by kind would draw such a template, changes the IR and the labels' rule, and is left for 0.2.

- A zone index that is not plain ASCII digits (a superscript two, a string of more than 4300 digits) no longer ends in a traceback with exit code 1. It is listed as `az-unresolved`, like any zone the tool cannot name. A string of digits of more than 9 characters is treated the same. A fault pair covers it.

### Changed

- `AWS::CDK::Metadata`, the usage counter that every synthesized CDK template holds, is folded: counted and listed in the legend, not drawn, no `no-icon` note. Only that exact type is folded. A planted fault pair covers it: the template with the resource, and two look-alike types (`AWS::CDK::Trace`, `Custom::CDKMetadata`) that stay generic boxes. The fold table in `docs/labelling.md` lists it. The dev scores did not move and the five held-out drawings are byte-identical to the first run, but the tool changed after the freeze, so the held-out figure stays "not blind".
- The finder script of the skill says a Terraform file is "not read yet" instead of "not read in 0.1.0".
- 26 planted faults in 13 pairs, from 20 in 10.

## [0.1.0] - 2026-12-18

### Added (M4: CLI polish, the skill, pictures, 0.1.0 prepared)

- `aws-diagram-generator --version`, `PATH` in the usage lines, and plain words instead of Python exception names when a file cannot be read: no such file, is a folder (with a hint to pass a `.template.json` from `cdk.out` for CDK), permission denied.
- `draw` keeps an existing `.drawio` file that differs from what it would write and exits 3, unless `--force` or `-f` is given. Drawing the same bytes again is not a conflict. A probe found that a hand-edited output was silently overwritten.
- `draw` prints a summary line on standard error, such as `5 resources: 4 drawn, 1 folded. 0 not checked.`, and `ir` prints a `refused: code: reason` line on standard error when it refuses a template. The exit codes are documented in the README.
- The skill, `skills/aws-diagram-generator/SKILL.md`, with `scripts/find_templates.py`, which lists CloudFormation, SAM and synthesized CDK templates under a folder with the standard library only: it runs nothing, follows no symbolic link, and prints paths, kinds and sizes, never file text. CDK projects without `cdk.out` are listed as needing `cdk synth`, which the user runs.
- The plugin command `bin/aws-diagram-generator`, which runs the plugin's own locked copy with `python -I`, `src/aws_diagram_generator/__main__.py`, and `.claude-plugin/marketplace.json` so the repo is its own marketplace. Tests run it inside a folder that holds a fake package, a bad `uv.toml` and a bad `pyproject.toml`.
- A trigger test, `evals/run_trigger.py` with 7 cases in `skill-evals/`: 14 live runs on `claude-sonnet-5-5`, 14 passed, recorded in `skill-evals/last-run.json`. `measure.py` reads the record, and a test fails when the description changes after it. `evals/run_skill_e2e.py` judges a full run of the skill in Claude Code; it is written and tested offline and has not been run.
- The README: three pictures of one development stack drawn by this tool, the model alone and cfn-diagram (`evals/baseline/export_demo.py` makes them from the recorded files), a Quickstart that was run on a clean copy, Install, agent setup, Use it in Claude Code, exit codes, Troubleshooting rows, Privacy and Limits.
- `evals/baseline/check_redraw.py` and `heldout-redraw.json`: the held-out stacks drawn again by the tool as it is, compared with the files of the first run. 5 of 5 are byte-identical. `measure.py` fails when the record does not belong to the tool as it is.

### Fixed (found when CI first ran)

- The test that checks the flags named in the skill against `draw --help` failed on GitHub Actions, where typer draws the help in colour and the codes split a flag such as `--png` in pieces. The test strips the codes first. The command was not affected.

### Fixed (found by a security review of the whole tree, before 0.1.0)

- A link at the output path is never written through, with or without `--force`: a repository could commit `stack.drawio` as a link to `/dev/zero` (the comparison read it until memory ran out) or to a path that did not exist yet (the tool created it). The output is compared with at most one byte more than the new bytes, opened without following links, and refused when it is not a regular file. A pipe at the output path no longer blocks.
- `--svg` and `--png` follow the same rule as the `.drawio` file. Before, they replaced an existing file of that name without `--force` and wrote through a link. draw.io is now given a file in a private folder, and the result is copied in by the tool's own guard.
- A pipe or a device named like a template no longer blocks the tool or the finder script. It is refused as `not a regular file`.
- `Fn::Sub` is read in one pass. A 1 MB string of `${` took minutes with the old pattern.
- A reference count above 1,500 or 1,000 imported names is refused (`too-many-edges`, `too-many-imports`), and Graphviz gets 30 seconds, not 120. A 759 KB template with 500 resources and many references took 2 minutes and 4 GB in Graphviz.
- A number of more than 4,300 digits is refused as `parse-error`, where it was a Python traceback with exit 1, the code for "refused".
- `ir` no longer crashes on a logical ID that holds a lone surrogate, and `ir -o` follows the `draw` rules: the file must end in `.json`, an existing file that differs is kept without `--force` (new flag), and exit 3 when it was not written.
- The summary line names the kinds of not-checked notes, so the skill does not have to open the drawing, and the skill says to quote every path, to run `draw` only and not `ir`, and not to open the drawing. The finder script leaves out templates whose names hold shell characters and says how many.
- The end-to-end runner allows only the finder script by its path and `aws-diagram-generator draw`.

### Changed

- The sdist leaves out `CLAUDE.md`, `.claude`, `.github` and the pre-commit config.
- The README says that the tool changed after the freeze (11 files, three of them parser files, none of them the placement, the layout or the writer), and what shows that the drawings did not: 5 of 5 held-out drawings are byte-identical to the first run.
- `SPEC.md` no longer says the skill calls `uvx`: it calls the plugin's own command, because `uvx` run inside the user's project reads that folder's `uv.toml` and `pyproject.toml`.

### Added (M3: one scorer, two baselines, the first held-out run)

- `evals/harness/score.py`: one scorer for every contender. It reads a `.drawio` file and the labels and nothing else, and gives containment, missing, invented, overlaps and crossings. Containment is "not scored" for a contender that draws no frame holding another box. `evals/measure.py` runs it on the dev stacks drawn with the grid and fails if it disagrees with the IR scorer.
- `evals/baseline/run_llm_only.py`: the model-only baseline through `claude -p` in a clean session (no tools, no MCP servers, no project files), with a cap on each call and on the total, and the task text hashed. Ledger in `evals/baseline/llm-only.json`: `claude-sonnet-5-5`, 15 calls, an estimated 0.94 dollars at list prices, run on the maintainer's subscription.
- `evals/baseline/run_cfn_diagram.py`: cfn-diagram 1.1.40 run on the public stacks only, in an empty home, with no AWS variable, under a macOS sandbox profile that denies the network. Record in `evals/baseline/cfn-diagram.json` with the install size.
- `evals/baseline/run_tool.py` and `record_freeze.py`: the tool is run on the dev stacks, then frozen with a hash of every source file, then run once on the 5 held-out stacks. A second held-out run, or a run with a changed tool or scorer, is refused. `make evals` reports whether the tool and the scorer are still the frozen ones, and prints a change as "not blind".
- Results: on the held-out stacks the tool and the model-only baseline both put 59 of 59 resources in the labelled frames. cfn-diagram draws no frame, so containment is not scored for it. The README has the table, the setup of each baseline and what the figures do not show.
- The drawings and replies of every run are kept in `evals/baseline/runs/`, byte for byte. Pre-commit leaves them alone.

### Changed

- `drawfile.read` accepts up to twelve decimals in a coordinate (it was six), because cfn-diagram writes seven. The overlap count can treat a box wholly inside a frame or container as nested, for files that do not set parent links. The default is unchanged, so the layout figures are the same.
- The README states that the held-out figure was not lower than the dev figure, that the model had the rule in its prompt, and what that leaves unshown.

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
