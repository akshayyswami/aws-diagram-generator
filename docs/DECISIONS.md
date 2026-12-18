# Decisions

One entry per decision that changes architecture or scope. Newest first.

## 2026-12-18: what the peer survey changes

- **Decision:** adopt three things from the eight peers read (cfn-diagram, drawio-mcp, drawio-mcp-server, sample-drawio-mcp, diagrams, aws-radar, diagram-ai-generator and the AWS MCP servers repo): a picture in the first screen of the README (all eight have one), a supported-resources reference generated from the shape map (six of eight have a features or tools reference), and a configuration table (five of eight). Skip `server.json`, Docker and an examples folder: no peer has them and v0.1 ships no server.
- **Why:** the survey shows where a reader expects to find proof and reference. Nothing was copied from any peer.
- **Alternatives:** none of the missing features seemed worth adding beyond these.

## 2026-12-18: held-out stacks, and which run is quoted

- **Decision:** 10 dev stacks and 5 held-out stacks. The held-out labels are frozen with checksums in M1, the stacks are not opened while building, and they are scored first in M3. The README quotes that first run. Later fixes are reported separately and marked "not blind".
- **Why:** rules written with a stack in view say little about other stacks. A deterministic parser will look perfect on the stacks it was built on.
- **Alternatives:** one set of 15 (the headline would be a regression number); a bigger held-out set (labelling cost, with no step in v0.1 that needs it).

## 2026-12-18: the number, the baselines and who scores them

- **Decision:** the headline is the share of labelled resources drawn in the right frame. Missing, invented, overlapping and crossing counts sit next to it. Baselines are an LLM-only run and cfn-diagram, each run once and recorded, settings written down. One scorer reads only the `.drawio` file and the labels, for every contender. If a tool draws no frames, containment is "not scored" for it, not 0. Whether cfn-diagram nests resources is checked by running it in M3.
- **Why:** the brief's three figures are three claims. Containment is the claim in the thesis (compiled from the code). Scoring from the file alone means the tool cannot grade itself through its own IR.
- **Alternatives:** one composite score (hides which part is good); baseline against the LLM only (a reader who knows cfn-diagram would ask why it is missing).

## 2026-12-18: placement rule and folded types

- **Decision:** a resource sits in the lowest frame that holds all of its subnets, drawn once. Plumbing types (IAM, Lambda permissions and versions, route associations, security-group rule resources) are folded: not drawn, but counted and listed in the legend. `unaccounted` must be 0.
- **Why:** a resource in two AZs has no single right subnet, and copying it into both makes the count wrong. Drawing every IAM role and route association makes a diagram nobody reads, and dropping them without a count would be silent.
- **Alternatives:** the first subnet (arbitrary); one copy per subnet (duplicates resources); draw everything (unreadable); hide types with a flag only (hides by default what the reader may need).

## 2026-12-18: templates are untrusted input

- **Decision:** never run `cdk synth`, `sam build` or any project code. Read YAML with a safe loader that knows the CloudFormation tags and no object tags. Cap file size, nesting depth and resource count. Over a cap, or an unsafe tag, the result is "not checked" and a non-zero exit.
- **Why:** `cdk synth` executes the user's code. A diagram tool that can be made to run code or hang by a crafted template is a bad tool to put in CI.
- **Alternatives:** run `cdk synth` for the user (convenient, unsafe); no caps (a hang is a denial of service).

## 2026-12-18: scope cuts against the first draft

- **Decision:** IAM-granted access edges move to v0.2. The GitHub Action stays at v0.4. Account and region frames come from flags, off by default. `DependsOn` gives no edge.
- **Why:** IAM edges need policy evaluation (wildcards, conditions, SAM policy templates) and double the hand-written truth. A template says nothing about the account or region it is deployed to. `DependsOn` is ordering.
- **Alternatives:** keep IAM edges in v0.1 (a week more, mostly in cases that need "not checked"); infer the region from an AZ literal (guessing).

## 2026-12-18: kind is CLI plus skill, MCP later if needed

- **Decision:** scaffold as `cli,skill`. An MCP wrapper is added in M4 only if a skill that calls `uvx aws-diagram-generator` leaves a real gap, such as clients without skills.
- **Why:** the tool is file in, file out, so an MCP server adds a second install path and a wider public surface before the CLI does anything.
- **Alternatives:** `cli,mcp,skill` from day one (more to keep green, nothing to run it against yet).

## 2026-12-18: name

- **Decision:** `aws-diagram-generator` for the repo and the PyPI package.
- **Why:** it matches what people type. The name is free on PyPI and npm today. Two unrelated one-star repos share it on GitHub under other accounts, which does not matter because repo names only need to be unique per account.
- **Alternatives:** `cloudformation-diagram` (narrower than the later Terraform plan); a suffix such as `-cli` (not needed while the plain name is free).
