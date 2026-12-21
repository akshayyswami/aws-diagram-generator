# aws-diagram-generator: spec

## Thesis

Architecture diagrams compiled from your infrastructure code, not imagined by a model.

## Problem

Asking a model for a `.drawio` file gets you boxes in odd places, missing resources and a picture that drifts from what's deployed. Layout is a geometry problem and inventory is a parsing problem. Neither should be left to a model. The model's part is meaning (what to group, what to call it, which flows matter), and that comes in a later version through a skill. The compiler's part is truth and geometry.

## Who uses it

Engineers and architects on AWS who need diagrams for docs, reviews and proposals, kept in sync with the code.

## v0.1 scope

- Input: one CloudFormation template per run, JSON or YAML. CDK is read from the synthesized template in `cdk.out/`. SAM templates are read as written: `AWS::Serverless::*` resources are drawn as they are and the SAM transform is not run.
- The tool never runs `cdk synth`, `sam build` or any code from the project it reads.
- Intermediate representation (IR): resources, frames, edges, and a list of everything "not checked".
- Frames: VPC, availability zone, subnet. Account and region frames come from the flags `--account` and `--region` and are off by default, because a template does not say where it is deployed. An AZ is resolved from a literal or from `Fn::Select [n, Fn::GetAZs]`. Anything else leaves the subnet directly under its VPC and is listed as not checked.
- Placement rule: a resource sits in the lowest frame that holds all of its subnets. One subnet: that subnet. Subnets in two AZs: the VPC, drawn once. No VPC config: outside every VPC.
- Edges: `Ref`, `Fn::GetAtt`, `Fn::Sub` references, event source mappings, SAM `Events`. `DependsOn` is ordering, not architecture, and gives no edge. `Fn::ImportValue` gives an external-reference marker.
- About 40 common resource types mapped to draw.io's AWS shape library by style name. No icon files are bundled. Any other type becomes a dashed generic box labelled "not checked: no icon". It is never dropped.
- Folded types: IAM roles and policies, Lambda permissions and versions, route-table associations and routes, security-group rule resources and similar plumbing are not drawn as boxes. They are counted and listed in the diagram's legend. Every template resource is drawn, folded with a reason, or a generic box. The count of resources that are none of these is `unaccounted`, and it must be 0.
- Deterministic layout with nested frames, written as `.drawio` (mxfile XML). Same template in, same bytes out, whatever the key order or file format.
- Limits on input size, nesting depth and resource count. Over a limit is "not checked" with a non-zero exit, never a crash or a partial picture presented as whole. YAML is read with a safe loader that knows the CloudFormation tags and no object tags.
- SVG and PNG export through the draw.io command line when it is installed. Without it the tool says "not checked: draw.io not found" and writes the `.drawio` file only.

## Non-goals

- Drawing from a prompt with no code or spec behind it (a later version adds an interview that writes a spec first).
- IAM-granted access edges, Terraform, the GitHub Action: v0.2 and later.
- Pixel-perfect styling. Correct and clean comes first.
- Showing what is deployed. The tool draws what the template says.

## Architecture

Python package: parse, IR, layout, `.drawio` writer. `core/` holds the pure logic and does no I/O. `adapters/` reads files and calls the layout engine. `cli.py` stays thin. Details and the diagram: [architecture.md](architecture.md).

The layout engine was chosen in M2 by measurement, on the dev stacks only. The three candidates:

1. Graphviz `dot` with clusters, coordinates read back as JSON. System dependency.
2. elkjs layered layout through a thin Node helper. Node dependency. elkjs is EPL-2.0, so bundling means shipping its licence.
3. A pure-Python nested grid with no edge optimisation. A control, and a fallback with no dependencies.

Lowest overlaps plus crossings, with byte-identical output over repeated runs and several `PYTHONHASHSEED` values, wins. A tie goes to fewer system dependencies. The result is in `DECISIONS.md`: Graphviz `dot`, with the nested grid as the fallback when it is not installed.

A skill on top reads a repository, finds the templates and calls the CLI through the plugin's own command, `bin/aws-diagram-generator`, which runs a locked copy of this project (see `DECISIONS.md`: `uvx` run in the user's folder would read that folder's uv settings). An MCP wrapper is not built: the skill left no gap that needed one.

## The number

**Resources drawn in the right container.** Over the labelled resources of every stack: a resource counts when it exists in the `.drawio` file and its chain of frames equals the labelled chain (VPC, AZ, subnet, or none). Missing and misplaced both count against.

Printed next to it, in the same JSON and the same README table:

- `missing`: labelled resources absent from the diagram.
- `invented`: boxes with no resource behind them.
- `overlaps`: pairs of boxes that overlap and are not nested in each other.
- `crossings`: pairs of arrows that cross, as straight segments between box borders, the same method for every contender.

Baselines, on the same stacks and with the same task text (including which types are folded), run once and recorded in `evals/baseline/` with the date and settings. CI never re-runs them.

- **LLM-only:** the same model asked to write the `.drawio` file directly. One run per stack, so one sample and not a distribution. Model id, date and token counts recorded.
- **cfn-diagram:** pinned version, settings written down. If it draws no frames, containment is "not scored" for it, never 0.

The scorer reads only the `.drawio` file and the labels, never this tool's IR, so every contender is scored by the same code. The XML is read with a parser that refuses entity tricks, because the model's output is untrusted too.

Stacks: **10 dev stacks**, which the code is written with in view and which are a regression check, and **5 held-out stacks**, labelled and frozen with checksums in M1, not opened while building, and scored first in M3. The figure quoted in the README is the held-out first run. Fixes made after it are reported separately and marked "not blind".

Sources are public and licensed, each recorded with URL, commit, licence and checksum in `evals/fixtures/SOURCES.md` (dev) and `evals/fixtures/SOURCES.heldout.md` (held out): the AWS CloudFormation sample templates and the AWS SAM CLI app templates, both Apache-2.0, fetched unmodified at a pinned commit. A source with an unclear licence is skipped. CDK synth output is not in the set yet: it needs `cdk synth`, which this project never runs on its own, so it waits for a go from the maintainer. The SAM share is thin, one dev stack and one held-out stack, because most of the SAM app templates are Jinja files that do not parse as YAML.

What it leaves out: fidelity to the template and tidiness, not beauty and not how draw.io renders the file. The labels were written from the template text and `docs/labelling.md` by agent sessions before the parser existed, not by hand. The dev labels and the held-out labels came from two different sessions, and the session that wrote the parser did not open either set. The README says so. Because the labels follow the same written rule as the code, the dev figure mostly shows that the code follows the page. The held-out run in M3 is the one that can show a gap, because it contains types the placement tables do not list.

Reproduce: `make evals`.

### Labels

One file per stack in `evals/labels/<stack>.yaml`:

```yaml
stack: two-az-web          # the file name without .yaml, in labels/ and in evals/fixtures/stacks/
split: dev                 # dev or heldout
resources:
  Vpc: {type: AWS::EC2::VPC, container: []}
  WebFn: {type: AWS::Lambda::Function, container: [Vpc, Az0, SubnetA]}
  WebRole: {type: AWS::IAM::Role, folded: iam plumbing}
```

Every resource has either `container` (drawn; the frames outermost first, `[]` for region level) or `folded` (a reason). `make evals` rejects a file that breaks this.

## Planted faults

Ten pairs, twenty entries, in `evals/faults.yaml`. Each pair is a hard input and its look-alike that must come out the other way. A miss in either direction fails the run. The gate has been on since M1.

| Pair | Hard input | Look-alike |
|---|---|---|
| unknown-type | unknown type becomes a generic box | known types keep their shape |
| lambda-and-vpc | Lambda with `VpcConfig` is in its subnet | Lambda without it stays outside the VPC |
| many-subnets | resource in two AZs sits in the VPC, once | resource in one subnet stays in it |
| cycle | circular reference reported, no hang | security groups naming each other are valid |
| cross-stack | `Fn::ImportValue` becomes an external marker | `Ref` to a parameter adds nothing |
| fn-sub | `${Bucket.Arn}` makes an edge | `${AWS::Region}` and `${!Literal}` do not |
| conditions | conditional resource drawn and marked | unconditional resource not marked |
| event-sources | event source mapping and SAM `Events` make edges | `Lambda::Permission` and `DependsOn` do not |
| determinism | reordered and reformatted input gives the same bytes | a changed template changes the output |
| hostile-input | oversized, too deep or tagged input is refused | a valid 400-resource stack is drawn in full |

## Milestones

Vertical slices, one per session. Each ends with `make check` green and a changelog entry.

- M0 (done 2026-12-18): plan, scaffold, this spec, the faults declared in `evals/faults.yaml`, label schema and a `measure.py` that says plainly nothing is measured yet. Acceptance: `make check` green, a hand-edited README figure fails it, a planted em dash fails it.
- M1 (done 2026-12-18): CloudFormation parser to IR: resources, placement rule, edges, folded and generic accounting, input limits. 10 dev and 5 held-out stacks with labels, the fault fixtures, the gate on. Acceptance: containment on the dev stacks measured by `make evals`, all 20 faults pass, `unaccounted` is 0, held-out labels frozen with checksums. Result: all 20 faults run and pass (10 caught, 10 allowed), 105 of 105 labelled dev resources are in the labelled frames, `unaccounted` is 0 on all 153 dev resources, and 10 held-out files are frozen in `evals/heldout.SHA256SUMS`. The dev result is a regression check, not a claim: see "What it leaves out" above. The rules are in `docs/labelling.md` and the choices in `docs/DECISIONS.md`.
- M2 (done 2026-12-18): layout bake-off, keep the winner, `.drawio` writer with AWS shapes and a legend for not-checked and folded items. Acceptance: output passes a structural validator in CI, opens in draw.io locally on every dev stack, overlaps and crossings are measured from the real file. Result: Graphviz `dot` wins with 0 overlaps and 8 crossings on the 10 dev stacks against 9 for elkjs and 53 for the nested grid, all byte-identical over three hash seeds. Every dev stack was drawn by `draw` and exported to SVG and PNG by the draw.io desktop app. `draw` exists since M2 in a first form (`--layout`, `--svg`, `--png`); M4 polishes it. The choices are in `docs/DECISIONS.md`.
- M3 (done 2026-12-18): independent scorer, model-only and cfn-diagram baselines, first run on the held-out stacks, a side-by-side table of numbers. Acceptance: every contender scored by one script, every README figure in an eval marker. Result: the tool and a model that was given the written rule both put all 59 held-out resources in the labelled frames; cfn-diagram draws no frame, so containment is not scored for it. The model run, the cfn-diagram install and the one held-out run each had a go from the maintainer. The side-by-side pictures of one stack are in M4. The choices and what was found on the way are in `docs/DECISIONS.md`.
- M4 (done 2026-12-18; 0.1.0 released 2026-12-19, 0.1.1 the same day, 0.1.2 on 2026-12-21): CLI polish (`draw` keeps a file it did not write, a summary line, exit codes documented), the skill with its finder script and plugin command, a live trigger test (14 of 14), README with pictures of one stack drawn three ways, `/security-review`, 0.1.0 prepared. One full run of the skill in Claude Code was made on 2026-12-21: 2 runs, 0 passed all six checks (the finder was not run and the answer did not use the summary line's words; the file was drawn and nothing else ran), see `skill-evals/first-e2e.json`. After a change to steps 1 and 4 of the skill, a second record, `skill-evals/last-e2e.json`: 2 runs, 1 passed all six (the one miss was a fault in the check, since fixed). Not done: the marketplace install lines typed as `/plugin` commands in a session (they were run as `claude plugin` commands in a throwaway config, against 0.1.0), and posts, which need a go.

## Later

v0.2 Terraform plan JSON and IAM-granted access edges. v0.3 interview mode and `architecture.yaml`, numbered flows. v0.4 GitHub Action with a drift view.

## Distribution

Claude Code plugin (skill), `uvx aws-diagram-generator` from PyPI. The Action and an MCP server come later if they earn their place.

## GitHub

- Description (under about 120 characters, with the search phrase in it): AWS architecture diagrams from CloudFormation templates: nested VPC and subnet frames, deterministic draw.io layout.
- Topics (up to 20): aws, aws-architecture, architecture-diagram, cloudformation, drawio, diagrams-as-code, infrastructure-as-code, aws-cdk, aws-sam, python, cli, llm, claude-code, claude-code-plugin, agent-skills, codex, cursor.
- The repo is not on GitHub yet. Names checked on 2026-12-18: `aws-diagram-generator` is free on PyPI and npm.
