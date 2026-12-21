# Decisions

One entry per decision that changes architecture or scope. Newest first.

## 2026-12-18: the layout engine is Graphviz dot, with the nested grid as the fallback

- **Decision:** `draw` lays out with Graphviz `dot`, top to bottom, when it is installed. When it is not, or when it fails, `--layout auto` draws the nested grid and writes "not checked: layout-engine" into the legend of the file and to stderr. `--layout dot` does not fall back: it exits 3 and writes nothing. Graphviz is a separate program found on the PATH. It is not bundled and the tool never installs it. No text from the template goes into the DOT source: nodes are `n0`, `n1`, and a frame's title is an empty cell of fixed size.
- **Measured:** the 10 dev stacks, 121 boxes and 71 arrows, each file read back by `evals/harness/drawfile.py`, drawn in three fresh interpreters with `PYTHONHASHSEED` 0, 1 and 777. Every contender gave byte-identical files across the three.

  | Contender | Overlaps | Crossings | Cut-off titles | Needs |
  |---|---|---|---|---|
  | dot, top to bottom | 0 | 8 | 0 | Graphviz |
  | dot, left to right | 0 | 8 | 0 | Graphviz |
  | elkjs layered, right | 0 | 9 | 0 | Node and elkjs |
  | elkjs layered, down | 0 | 9 | 4 | Node and elkjs |
  | nested grid | 0 | 53 | 0 | nothing |

- **Rule, as written in the spec:** a contender is eligible only if its files have no structural problem, every box matches the IR, no frame title is cut off and the bytes are equal across runs and seeds. The lowest overlaps plus crossings wins. A tie goes to fewer system dependencies, then the smaller page, then the name. ELK down is out on the titles. dot has the lowest total. Top to bottom and left to right tie at 8, and top to bottom wins on page size (about 5.7 million square pixels over the ten pages against 6.0 million). The rule is code in `evals/harness/winner.py`, with tests.
- **Why:** the gap between dot and ELK is one crossing in 71 arrows, which a different version of either could change, so this is a choice by the rule and not by a margin. It would come out the same on the tie break: one install instead of two, and no licence text to ship. The gap to the grid is large, and the grid ignores arrows by design: it is the control, and the fallback that costs nothing to install.
- **What changed during the bake-off:** the first run drew each box as a 64 pixel icon with no room for its label, and the pictures showed labels running into each other and frame titles cut off. That was fixed for every contender at once: a box now has a slot that holds its label, every engine is given the slot, and a frame has a least width for its title. The table is from after that change. The grid went from 39 to 53 crossings with it, which shows how little the grid's figure says about layout and how much it says about luck.
- **Record:** `evals/baseline/layout-bakeoff.json`, made on 2026-12-18 with Graphviz 16.1.2 (20261121.0218), elkjs 0.12.2 and Node 26.9.0. CI cannot run dot or ELK. It redraws the nested grid on every push and fails if the record no longer matches what the grid draws, which catches a record that went stale after a change to the writer or the diagram. `measure.py` also redraws the winner when the installed Graphviz is the recorded version. `make bakeoff` runs all five again and rewrites the record. elkjs was installed outside the repository with install scripts off, and only a 10 line helper, `evals/bakeoff/elk.mjs`, is in the repo.
- **Left open:** two machines with different Graphviz versions can place boxes differently, so the same template can give different bytes. Same template, same machine, same bytes is what is measured. The README says so under Limits.
- **Alternatives:** ELK as the engine (two installs and its EPL-2.0 licence to ship, for one crossing fewer on a table where it came second); the grid alone (53 crossings); our own crossing reduction (more code to own than the problem needs).

## 2026-12-18: M2 rules for the file and the counts

- **Decision:** (1) A resource is drawn as a 64 pixel icon with its label under it, and a frame is a draw.io container, so a child's parent in the file is the innermost frame of its chain and its position is relative to that parent. (2) Labels are plain text. `html=1` is never set, characters XML cannot hold and invisible format characters such as right-to-left overrides are dropped, so a template cannot put markup or a reordered name into a label. (3) Shapes are draw.io's own AWS stencils, named by style, with no icon file bundled. The one table is `core/shapes.py`, and `scripts/check-drawio-shapes.py` checks its names against an installed draw.io (39 of 39 found in draw.io 31.3.2). (4) The legend is one box under the picture with the id `legend`. It lists folded resources by reason and every "not checked" code with the resources it is about. (5) An overlap is two boxes whose areas intersect and that are not parent and child. A box drawn over a frame it is not in counts. (6) A crossing is two arrows that cross, each taken as a straight segment between the borders of its two boxes, in exact arithmetic. Arrows are drawn as straight lines, so the picture and the count describe the same thing. (7) The scorer, `evals/harness/drawfile.py`, reads only the file. It uses the expat parser directly and refuses a DOCTYPE, and so every entity, in any encoding. It reads plain files only, up to 8 MiB and 16 levels, and refuses a compressed `<diagram>` until M3 needs one. (8) `draw` exits 0 when done, 1 when the template is refused, 2 for a bad flag and 3 when something asked for was not produced. Its output must end in `.drawio`, so a template can never be the output.
- **Why:** a fair count needs one ruler that every engine is measured with, and a ruler that reads the file cannot be flattered by the tool's own model. Straight arrows cost some looks, and they keep the crossing count from depending on a router. Plain labels close the cheapest way to get markup into a picture from a hostile template.
- **Not measured:** an arrow that runs across a box, a frame title or a label that is not at either end (the picture of `ecs-fargate-private-vpc` has several), and a label wider than its slot (200 pixels), which runs over into the gap. Both are in the README under Limits. A count of arrows over boxes is a candidate for M3, when the scorer is shared with the other tools.
- **Alternatives:** orthogonal arrows (prettier, but the count would then depend on a router the scorer does not have); HTML labels (wrapping for free, at the price of markup in labels); reading compressed files now (a zip bomb to guard against, with no file that needs it yet).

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

## 2026-12-18: the scorer for every contender, and how it was checked

- **Decision:** one script, `evals/harness/score.py`, scores the tool, the model-only baseline and cfn-diagram from the `.drawio` file and the labels alone. A box is a resource when one whole line of its label is the logical ID. A frame is a box named like a VPC, a subnet or a used availability zone. A resource's chain is the frames larger than its box that hold its centre, outermost first, taken from geometry and not from the file's parent links. A second box with a used name is a duplicate. A box that matches nothing is invented, unless it is an ellipse, which is a marker. A file that cannot be read scores every resource as missing. Containment is "not scored" when no frame holds another box.
- **Found on dev output, before the freeze, and fixed in the scorer for every contender:** (1) cfn-diagram writes coordinates such as `121.2890625`, and the reader allowed six decimals, so a valid file scored as empty. It allows twelve now. (2) cfn-diagram draws the VPC and each subnet as 50 by 50 icons, and the first rule counted an icon named like a VPC as a frame, which gave it a containment figure of 51%, made of the resources that need no frame. A frame now has to hold another box to count as drawn, so cfn-diagram is "not scored", as the plan said for a tool that draws no frames. (3) A frame whose centre fell inside a smaller frame took that frame as its holder, so a VPC could sit inside its own subnet. A holder must be larger. (4) A flat file whose boxes sit visually inside an unparented frame was counted as overlaps. A box wholly inside a frame or a container is nested for the overlap count.
- **Check:** the scorer, run on the tool's own dev drawings, gives 105 of 105 and the same 0 overlaps and 8 crossings as the layout record. `make evals` runs that cross-check on every push and fails if the file scorer and the IR scorer disagree on the dev stacks.
- **Why:** a tool that grades its own picture through its own IR cannot be compared with one it has no access to.
- **Alternatives:** score cfn-diagram's icons as frames and print 51% (it would read as a weak attempt at nesting, when nesting is not attempted); leave the reader at six decimals (one contender would be scored as empty because of a number format).

## 2026-12-18: the model-only baseline

- **Decision:** `claude-sonnet-5-5`, one call for each of the 15 stacks, through `claude -p` in a clean session: `--tools ""`, `--strict-mcp-config` with no servers, `--setting-sources project` from an empty folder, `--disable-slash-commands`, `--no-session-persistence`, a one-line system prompt, no project memory, API keys removed from the environment, a cap on each call and a cap of 3 dollars on the total. The task text is `evals/baseline/llm-only-task.md`: a short preamble, the stack, and two sections of `docs/labelling.md` word for word (the chain, and the arrows). It says the style is not scored. Its sha256 is in the ledger, and the runner refuses to continue if the text changes.
- **Why:** the baseline answers "could you just ask a model". It had to be given what a right answer is, or the comparison would be about guessing the labelling rule. That makes it generous to the model, and the README says so.
- **Cost:** it ran on the maintainer's Claude subscription, not an API key (`apiKeySource: none`, no key in the environment, and `--bare` was not used because it would need one). The costs in the ledger are the list-price estimates that Claude Code reports. Nothing was charged. Claude Code 2.1.273.
- **Not done:** more than one sample for each stack, so the run-to-run spread is not measured; a model given no rule; any other model; retries (a reply with no file counts as missing).
- **Alternatives:** `--bare` with an API key (a charge, and the maintainer chose the subscription); the rule left out of the prompt (a different and more interesting question, and it can be run later).

## 2026-12-18: cfn-diagram as the second baseline

- **Decision:** `@mhlabs/cfn-diagram` 1.1.40 (not the npm package named `cfn-diagram`, version 0.0.1), from registry.npmjs.org, installed with `npm install --ignore-scripts` in a new empty folder outside the repository, with the maintainer's go in the session. 184 packages and 40.8 MB of files (69.4 MB on disk). Only its `draw.io` command ran, in CI mode, on one local public stack at a time, in an empty home folder with no AWS variable, under a macOS `sandbox-exec` profile that denies the network and any write outside the output folder. Its other commands (`browse` reads AWS) and any option that runs `cdk synth` were not used. The folder was removed after the runs. Before it ran I read its entry point, the `draw.io` command, the template parser and the part of the generator that writes the file, looking for network, AWS and process use. Its dependencies were not audited, which is why the sandbox is there.
- **Why:** a reader who knows cfn-diagram would ask why it is missing. The sandbox turns a surprise into a failure.
- **Result:** it draws every resource as an icon with no frame, so containment is "not scored". Its manifest says version 1.1.40 and the settings are in `evals/baseline/cfn-diagram.json`.
- **Not done:** its other output modes, or a run with a filter. One run, default settings.

## 2026-12-18: the freeze, and the first held-out run

- **Decision:** `evals/baseline/record_freeze.py` writes `evals/baseline/frozen-before-heldout.json` once: the sha256 of every Python file of the tool, of the scorer and its reader, of the task text, of `docs/labelling.md` and of `uv.lock`, the Graphviz version and the checksum of the held-out sums file. It refuses to run twice. The three run scripts refuse a held-out run unless the freeze exists and the frozen files are unchanged, and refuse a second held-out run. The tool was run with `draw --layout dot`, so a missing Graphviz stops the run and does not fall back. After the freeze nothing was changed before the runs. `make evals` reports `heldout_tool_unchanged` and `heldout_scorer_unchanged`, and a later change is printed as "not blind".
- **Result:** the tool and the model-only baseline both put all 59 held-out resources in the labelled frames. cfn-diagram is not scored. I expected the tool to score lower on these stacks and it did not. I have not looked into why. The README says the model had the rule in its prompt, that the set is small, and that it does not show the tool beating the model on frames.
- **Why:** a held-out figure is only worth quoting if it was a first run with a tool that was fixed beforehand, and a reader can check that.
- **Alternatives:** record the hashes in the commit message only (not checked by anything); run the held-out stacks and tune until they pass (the thing the split exists to prevent).

## 2026-12-18: `draw` keeps a file it did not write

- **Decision:** `draw` refuses to replace an existing `.drawio` file whose bytes differ from what it would write, exits 3 and says `use --force`. The same bytes are not a conflict, so a second run is idempotent. `--force` replaces. The `.svg` and `.png` exports follow the same rule (this entry first said they were derived files that are always replaced, and the security review below showed why that was wrong).
- **Why:** a first-use probe on the CLI found that an edited output was overwritten without a word, and the whole point of an editable draw.io file is that people edit it. The default output name is the template's name, so a second run to the same place is the usual case.
- **Alternatives:** warn and overwrite (the edit is gone either way); write a numbered copy (litters the folder and hides which one is current); keep a backup (more files and still a surprise).

## 2026-12-18: the skill runs the plugin's own copy, never `uvx`

- **Decision:** the plugin ships `bin/aws-diagram-generator`, which Claude Code puts on the Bash tool's PATH. It installs from the plugin's lock file with `uv sync --frozen --no-dev --no-config` inside the plugin folder, keeps the virtual environment in the user's cache, and starts `python -I -m aws_diagram_generator`. The skill forbids `uvx` and `uv run` in the user's folder, and a test checks both.
- **Why:** the skill runs in a project that is not trusted. `uvx` or `uv run` there reads that folder's `uv.toml` and `pyproject.toml`, so a project could point the package index at its own server and get its code run, and a plain `python -m` would put the folder on the import path. The scanner plugin in this hub had the same problem and the same fix. The earlier SPEC line (`uvx aws-diagram-generator`) was written before this was thought through.
- **Cost:** the first run needs uv and the network once. Other agents get the skill as a folder and install the command with `uv tool install`, which is run by the person and not by the skill.
- **Alternatives:** `uvx --isolated --no-config` (works only after the package is on PyPI and still starts Python without `-I`); asking the user to install the command first (an extra step, and the skill could not be tried before a release).

## 2026-12-18: what the tool changed after the freeze, and how that is shown

- **Decision:** four tool files changed or were added after the held-out freeze (`cli.py`, `adapters/draw.py`, `adapters/files.py`, `__main__.py`), first for the first-use polish and the plugin, and then (11 files in all) for the security review below. Nothing in placement, layout or the writer changed. Three parser files changed (`refs.py`, `loader.py`, `build.py`), for a one-pass read of `Fn::Sub` that gives the same names, a refusal for a number of more than 4,300 digits, and two new limits. `make evals` still lists each as "not blind" and the held-out figure stays the first run. A new record, `evals/baseline/heldout-redraw.json`, holds the hash of every tool file and, for each held-out stack, whether the tool as it is draws the same bytes as the first run (5 of 5 do). `measure.py` fails when the record does not match the tool files, so the record has to be made again after any later change.
- **Why:** "tool unchanged since the freeze: False" alone says only that something changed. What a reader needs is whether the held-out result still describes the tool, and an identical redraw says it does for the drawings. It does not say the polish is bug free.
- **Not done:** re-scoring the held-out stacks. The scorer reads the files, and the files are the same.
- **Alternatives:** leave the freeze check to say False and say nothing (unreadable); make the polish in a second repo or a wrapper so that `src/` stays untouched (the polish is in the CLI, which is in `src/`); re-run the held-out stacks (a second look at data that was meant to be looked at once).

## 2026-12-18: the demo stack, and what the pictures can and cannot show

- **Decision:** the pictures use `ecs-fargate-private-vpc`, the largest development stack, chosen by that rule before any picture was opened. Each picture is a recorded file that the scorer read. The recorded model and cfn-diagram files were checked for links, scripts and embedded images before draw.io opened them, and `export_demo.py` does that check each time.
- **Why:** a stack picked because the tool looks best on it would be a form of tuning. On this stack the tool and the model alone tie on every count, and the README says so next to the pictures. What the pictures add to the tables is what the counts do not see: icons and frames against plain boxes, and a very different amount of clutter in the third.
- **Not done:** a GIF. The tool is a command that writes a file, and the picture of the file is the demo.

## 2026-12-19: a terminal GIF, after all

- **Decision:** `docs/img/demo.gif` (about 80 KB, 15 seconds), rendered by vhs 0.12.1 from `docs/demo.tape`, sits in the README's Install section. It shows the installed command drawing the demo stack, then refusing the fabricated `frame-name-clash` template, and a listing that shows no file was written for it. It was recorded with the 0.1.1 package from PyPI in an isolated tool folder, so the output on screen is what that command printed. The two templates are copied out of sight into a scratch folder first, and both are public or fabricated; no held-out stack is used.
- **Why:** it supersedes the "Not done: a GIF" line of 2026-12-18. The picture of the file is still the main demo. The GIF adds what a picture cannot: the command a user types, the summary line with its "not checked" count, and a refusal that writes nothing. The README alt text holds no figure, because the numbers on screen are not in `evals/results/latest.json`.
- **Not done:** a GIF of the skill in Claude Code, because the skill has not been run end to end.
- **Alternatives:** asciinema (needs a player, does not show on a GitHub README); a screen recording of draw.io opening the file (a large file, and draw.io is not part of this tool).

## 2026-12-18: the live trigger test, and the run that was not made

- **Decision:** the skill's description is tested live once: 7 requests (3 that should start it, 4 that should not), 2 runs each, `claude -p` with `claude-sonnet-5-5` in a clean session with this plugin loaded and read-only tools. 14 of 14 runs did what the case expects, at an estimated 0.73 dollars at list prices on the subscription. The record carries a hash of the description, and a test fails when the description changes without a new run. A second live check, one full run of the skill from request to file, was asked for and not approved, so `evals/run_skill_e2e.py` exists, is tested offline and has not been run, and the README says so.
- **Why:** whether the skill starts is the part that most often fails silently. The seven cases are small and mostly far from the skill's edge: the nearest quiet cases are about the same template files. It is evidence that the description is not broken, not a measure of how well it works on other prompts.
- **Alternatives:** `claude plugin eval` (runs in the user's own environment with all their plugins loaded, so the skill would be among dozens and the cost is higher; the cases are written in its format and still work with it).

## 2026-12-18: not changed after the freeze: `AWS::CDK::Metadata`

- **Decision:** `AWS::CDK::Metadata` stays a grey box with a `no-icon` note in 0.1.0. An own-data run on a CDK-style template showed it in every synthesized CDK stack, where a person would expect it to be folded.
- **Why:** folding it changes the fold table, which `docs/labelling.md` and the labels follow, and it changes drawings after the freeze for no gain in the measured figure. It belongs with a change to the rule, with the labels and the redraw record made again together.
- **Follow-up:** fold it in 0.1.1, with a planted fault pair for it.

## 2026-12-19: 0.1.1, and the frame-name clash is refused

- **Decision:** 0.1.1 holds three things that 0.1.0 deferred or got wrong. The README links to `docs/` are full https addresses, because the PyPI page of 0.1.0 showed seven links that did not open (a test now fails on a relative link, and the status line that called 0.1.0 unpublished is gone). `AWS::CDK::Metadata` is folded, with a fault pair. A subnet and an availability zone of one VPC with the same name make the tool refuse the template with `frame-name-clash`.
- **Why:** the first is a bug on the page people read first. The second is the follow-up written down on 2026-12-18: the resource is in every CDK stack and is not part of the architecture. For the third, a chain of frames is a list of names, so two frames of different kinds in one place are one frame to every later stage, and the tool drew one of them as the other. Refusing is the fail-closed answer that needs no change to the IR.
- **Alternatives:** key frames by kind, so a chain holds (kind, name). That draws the template, and it changes the IR schema and the rule the frozen labels follow, which is more than a patch release should do, for a case that needs an unusual ID. It stays as the 0.2 option. A `not checked` note that places the subnet outside every frame was rejected: the resources of that subnet would be drawn in no frame, which is a wrong picture and not an honest gap.
- **Held-out and "not blind":** the fold table and the placement code changed after the freeze, so the held-out result stays "not blind" and `heldout-redraw.json` was made again. The five held-out drawings are byte-identical to the first run, the dev containment did not move, and no held-out file was opened. `evals/baseline/llm-only-task.md` is the recorded prompt of the model baseline and still shows the old fold table, on purpose: the baseline was run with it.
- **Accepted:** the clash refusal is a whole-template refusal, so a template with that rare name pair gets no picture until the name changes. The refusal is blank, like every other one, and its text is fixed: the first version kept the full IR, and the `refused:` lines then printed every other note of the template, with a type or a name from it, to a reader that may be an agent. A fresh security read found that, and `ir` and `draw` now print one line.
- **Fixed in the same review:** a zone index such as a superscript two passed `str.isdigit()` and made `int()` raise, and so did a string of more than 4300 digits. The tool ended in a traceback with the exit code of a refusal. The index must now be ASCII digits, at most 9. This was older than 0.1.1, in `placement.py`.
- **Accepted, not changed:** a literal zone named `Az0` and a `Select [0, GetAZs]` zone are both the zone frame `Az0` and are drawn as one. A zone name that cannot be a logical ID (`Select 0`) would stop that, and would also rename the frames in every drawing, so it waits for 0.2 with the frame keys. A zone frame named like a conditional resource is drawn dashed, as a conditional box is. Both need a zone string that is a resource name and are not found in the dev or held-out stacks.

## 2026-12-18: the security review before 0.1.0

- **Decision:** a reviewer with no part in writing the code read the whole tree and tried hostile inputs. Eight findings were fixed, each with a test written first and seen to fail: an output link or pipe (the tool read `/dev/zero` until memory ran out, or created a file through a dangling link), exports that skipped the overwrite guard and wrote through links, a quadratic pattern on `Fn::Sub`, no cap on references and imported names (Graphviz ran 2 minutes and used 4 GB), a pipe named like a template, a number of more than 4,300 digits, a lone surrogate in a name, and `ir -o` with no guard. The skill and the finder script were hardened as well, because a file name or a name in the drawing is text from the repository that an agent would read.
- **Limits chosen by measuring:** Graphviz took 2 seconds at 2,000 arrows on 500 resources and ran past 2 minutes at 3,000, so the cap is 1,500 arrows and 1,000 imported names, and `dot` gets 30 seconds. The 15 stacks of the evals have at most 21 arrows each. The held-out drawings are byte-identical after all of it.
- **Accepted, with the reason:** (1) A subnet named like a zone frame of its own VPC takes the frame's place. It needs an unusual name, and the fix is to key frames by kind, which changes the IR and the frozen labels' rule, so it waits for 0.1.1 with a fault pair. (2) `shutil.which` looks in the current folder first on Windows. The tool was not run on Windows, and the README says so. (3) The time between the check of an output file and its write is closed for links and pipes by opening with `O_NOFOLLOW` and reading the type from the open file, and a file swapped for another regular file in that gap is not detected. (4) `evals/harness/drawfile.py` is quadratic in the number of cells, which matters only when someone runs the evals on an 8 MiB file from another tool. (5) The release workflow's checkout keeps its token, as in the kit's template. The job runs no `git push`. It is a point to raise with the kit, which every repo copies. (6) `uv sync` for the plugin builds the project with hatchling, which is not pinned in `uv.lock`. It runs only from the plugin's own folder with no config read. The README says so under Privacy.
- **Not checked:** draw.io was not launched, so whether the real program follows a link when it writes an export is untested. That is why exports go through a private folder. The wrapper was run once for real by hand after the review, in a scratch cache.
- **Why:** a tool that an agent runs inside a repository it did not write has to assume every name, file and link in that folder is hostile. The first release is the cheapest time to close this.
- **Alternatives:** keep the summary line as counts and let the agent open the drawing (reads names from the template into the agent's context); refuse names with spaces in the finder (skips real folders such as "Application Support").
