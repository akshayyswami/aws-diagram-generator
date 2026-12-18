# Decisions

One entry per decision that changes architecture or scope. Newest first.

## 2026-12-18: where the stacks come from, and who labelled them

- **Decision:** the 15 stacks are unmodified files from two public Apache-2.0 repositories (the AWS CloudFormation sample templates and the AWS SAM CLI app templates), fetched once at pinned commits, with URL, commit, licence and checksum recorded in `evals/fixtures/SOURCES.md` and `SOURCES.heldout.md`. The labels were written by agent sessions from the template text and `docs/labelling.md`, one session for the dev set and a different one for the held-out set, and the session that wrote the parser opened neither. The held-out stacks and labels are frozen in `evals/heldout.SHA256SUMS`, and `make evals` fails if one changes. `measure.py` never parses a held-out stack.
- **Why:** the plan said to write labels by hand before the parser. An agent labelling from a written rule keeps the order (labels first, parser second) and keeps the parser's author blind to the held-out set, at the cost of a number that mostly shows the code follows the page. The README says so. Fetching public files keeps company data out.
- **Left open:** CDK synth output is not in the set, because producing it means running `cdk synth`, which needs a go from the maintainer. SAM is thin: most SAM app templates are Jinja files that do not parse, so the set has one dev and one held-out SAM stack. Templates that use a preprocessor such as `!Rain::Embed` are refused by design and were swapped out.
- **Alternatives:** hand labels by the maintainer (slow, and the parser's author would still know the rules); labels written by the parser's author (not blind); synthetic stacks only (nobody would trust the number); scraping many repositories (licence work with no step that needs it).

## 2026-12-18: a refused template gives no picture

- **Decision:** a template over a limit, with an unsafe tag, an alias, a duplicate key, no `Resources` mapping or an unreadable file gets an IR with one refusal code and nothing else, and `ir` exits 1. The refusal codes are in `labelling.md`. Other "not checked" notes never change the exit code.
- **Why:** a partial picture of a hostile or broken template reads as a whole one. A missing file is a refusal too, not a traceback, so a fault run cannot crash on it.
- **Alternatives:** draw what parsed (hides the gap); exit 1 on every note (a diagram with one generic box would fail CI for no good reason).

## 2026-12-18: M1 rules for placement, arrows and refusal

- **Decision:** the placement tables, the folded types, the arrow rules and the input limits are written in [labelling.md](labelling.md), before the labels and before the parser, and a test compares those tables with the catalogue in the code. Four calls inside it: (1) a reference that only says where a resource lives (a subnet list, a `VpcId`) is not an arrow, because the nesting already shows it; (2) no arrow touches a VPC or subnet frame; (3) event source mappings, security group rules and listeners are folded types that still produce an arrow, because they are the only record of the link; (4) a template with a YAML alias, a merge key or a repeated key is refused, as are input over 1 MiB, over 500 resources or nested over 64 levels. The limits are CloudFormation's own where it has one.
- **Why:** an arrow from every instance to its subnet is noise on top of a frame that already says it. IAM-granted access is v0.2, so reading SAM `Policies` as arrows would sneak it in. CloudFormation itself does not accept aliases or merge keys, and an alias bomb is the cheapest way to hang a YAML reader, so refusing them costs no real template.
- **Alternatives:** every reference is an arrow (clutter, arrows into frames); a resource type not in the tables is guessed from its name (the tool never guesses); cap by time instead of size (a timeout is a hang that was allowed to happen).

## 2026-12-18: faults get a schema, and one fault text was wrong

- **Decision:** `expect` is read as follows, and `evals/measure.py` enforces it. `generic`, `external`, `conditional`, `not_checked` and `edges` must equal the observed set. `drawn` as a list means each id is drawn, as a number it means exactly that many boxes. `container` and `drawn_times` check the ids they name. `dropped` is the count of resources that are neither drawn, folded nor generic. `exit`, `crash` and `hang` describe the run. A directory input runs every template in it, and `limits.json` in that directory sets tighter caps for the run, so the oversized and too-deep fixtures stay small. `identical_bytes` compares the canonical IR bytes of all files in the directory. The hostile pair also names `too-many-resources`.
- **Why:** M0 left `expect` open on purpose. Set equality is the strict reading: a tool that reports extra things would pass a containment check and fail an equality check.
- **Correction:** the M0 text for the `fn-sub` pair called `$${Literal}` an escape. In CloudFormation the escape is `${!Literal}`, and `$${Name}` is a dollar sign followed by a variable. The AWS documentation says so, and the fixture and spec row now use `${!Literal}`.
- **Alternatives:** read `expect` as "contains" (cannot catch a tool that invents things); put 1 MiB fixtures in the repo (trips the large-file hook).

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
