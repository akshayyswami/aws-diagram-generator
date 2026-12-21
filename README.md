# aws-diagram-generator

**Architecture diagrams compiled from your infrastructure code, not imagined by a model.**

[![CI](https://github.com/akshayyswami/aws-diagram-generator/actions/workflows/ci.yml/badge.svg)](https://github.com/akshayyswami/aws-diagram-generator/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/akshayyswami/aws-diagram-generator/blob/main/LICENSE)

A command line tool and agent skill that draws AWS architecture diagrams from CloudFormation templates as editable draw.io files, with VPC, availability zone and subnet frames, and the same picture every time for the same template. CDK works from the synthesized template and SAM templates are read as written.

> Status: version 0.1.2, on PyPI and in the GitHub Releases. The Quickstart below runs from a clone and installs nothing.

![The tool's drawing of a public AWS sample stack: a VPC frame holding two availability zones and their subnets, resources with draw.io AWS icons, arrows between them, and a legend of the resources that were folded](https://raw.githubusercontent.com/akshayyswami/aws-diagram-generator/main/docs/img/demo-tool.png)

Not affiliated with Amazon Web Services or diagrams.net (draw.io). The tool refers to draw.io's own AWS shape library by name and bundles no icons.

## The number

What is measured: of all the labelled resources in a set of public CloudFormation stacks, the share that end up in the right frame (VPC, availability zone, subnet, or none). Missing and misplaced resources both count against. Next to it: boxes that match no resource, overlapping boxes and crossing arrows.

**Held-out stacks, first run: <!-- eval:contenders.tool.heldout.correct -->59<!-- /eval --> of <!-- eval:contenders.tool.heldout.labelled -->59<!-- /eval --> labelled resources are in the labelled frames (<!-- eval:contenders.tool.heldout.containment:.1% -->100.0%<!-- /eval -->)**, with <!-- eval:contenders.tool.heldout.missing -->0<!-- /eval --> missing, <!-- eval:contenders.tool.heldout.misplaced -->0<!-- /eval --> misplaced and <!-- eval:contenders.tool.heldout.invented -->0<!-- /eval --> boxes that match no resource. The tool was frozen on <!-- eval:heldout_frozen_on -->2026-12-18<!-- /eval -->, before the <!-- eval:stacks_heldout -->5<!-- /eval --> held-out stacks were run, with a hash of every source file in `evals/baseline/frozen-before-heldout.json`. It was run once on them, and the figure above is that first run. Scorer unchanged since the freeze: <!-- eval:heldout_scorer_unchanged -->False<!-- /eval -->. That flag is False when a changed file is outside `src/`, and two are: the fold table in `docs/labelling.md`, which gained one row for `AWS::CDK::Metadata` in 0.1.1, and `uv.lock`, which holds this project's own version number. No scorer file, no label and no held-out stack changed. Tool unchanged since the freeze: <!-- eval:heldout_tool_unchanged -->False<!-- /eval -->. <!-- eval:heldout_files_changed_count -->16<!-- /eval --> files changed or were added after it, and `make evals` lists each as "not blind". The tool files are first-use polish, the fixes from a security review of the tool and, in 0.1.1, the fold of `AWS::CDK::Metadata`, a refusal for a subnet and a zone of one VPC with one name, and the version number. The first two groups are: the command line and the draw command (an existing output file is kept, a link is never written through, a summary line), a new `safe_io.py` and `__main__.py`, the reader of template files, the time limit for Graphviz, and three parser files (a refusal above 1,500 references or 1,000 imported names, a refusal for a number of more than 4,300 digits, and a one-pass read of `Fn::Sub` that gives the same names as the old one). None was made to change the held-out figure. What shows that the drawings did not change is a second check: the tool as it is now draws all of the held-out stacks to the same bytes as the first run: <!-- eval:heldout_redraw_identical -->True<!-- /eval -->, checked on <!-- eval:heldout_redraw_on -->2026-12-21<!-- /eval --> with Graphviz by `evals/baseline/check_redraw.py`. CI has no Graphviz, so it checks only that this record belongs to the tool as it is: <!-- eval:heldout_redraw_current -->True<!-- /eval -->. The figure above stays the first run.

The same stacks, drawn by each contender and scored by one script that reads nothing but the `.drawio` file and the labels. A box counts as a resource when one line of its label is the logical ID. A frame counts when it holds another box.

| <!-- eval:stacks_heldout -->5<!-- /eval --> held-out stacks, first run | This tool | Model alone | cfn-diagram |
|---|---|---|---|
| Labelled resources | <!-- eval:contenders.tool.heldout.labelled -->59<!-- /eval --> | <!-- eval:contenders.llm-only.heldout.labelled -->59<!-- /eval --> | <!-- eval:contenders.cfn-diagram.heldout.labelled -->59<!-- /eval --> |
| In the labelled frame | <!-- eval:contenders.tool.heldout.correct -->59<!-- /eval --> (<!-- eval:contenders.tool.heldout.containment:.1% -->100.0%<!-- /eval -->) | <!-- eval:contenders.llm-only.heldout.correct -->59<!-- /eval --> (<!-- eval:contenders.llm-only.heldout.containment:.1% -->100.0%<!-- /eval -->) | not scored, <!-- eval:contenders.cfn-diagram.heldout.holding -->0<!-- /eval --> frames hold a box |
| Missing | <!-- eval:contenders.tool.heldout.missing -->0<!-- /eval --> | <!-- eval:contenders.llm-only.heldout.missing -->0<!-- /eval --> | <!-- eval:contenders.cfn-diagram.heldout.missing -->0<!-- /eval --> |
| Boxes that match no resource | <!-- eval:contenders.tool.heldout.invented -->0<!-- /eval --> | <!-- eval:contenders.llm-only.heldout.invented -->0<!-- /eval --> | <!-- eval:contenders.cfn-diagram.heldout.invented -->9<!-- /eval --> |
| Overlapping boxes | <!-- eval:contenders.tool.heldout.overlaps -->0<!-- /eval --> | <!-- eval:contenders.llm-only.heldout.overlaps -->0<!-- /eval --> | <!-- eval:contenders.cfn-diagram.heldout.overlaps -->0<!-- /eval --> |
| Arrows drawn | <!-- eval:contenders.tool.heldout.arrows -->18<!-- /eval --> | <!-- eval:contenders.llm-only.heldout.arrows -->18<!-- /eval --> | <!-- eval:contenders.cfn-diagram.heldout.arrows -->127<!-- /eval --> |
| Crossing arrows | <!-- eval:contenders.tool.heldout.crossings -->0<!-- /eval --> | <!-- eval:contenders.llm-only.heldout.crossings -->3<!-- /eval --> | <!-- eval:contenders.cfn-diagram.heldout.crossings -->99<!-- /eval --> |
| Boxes drawn, legend not counted | <!-- eval:contenders.tool.heldout.boxes -->66<!-- /eval --> | <!-- eval:contenders.llm-only.heldout.boxes -->66<!-- /eval --> | <!-- eval:contenders.cfn-diagram.heldout.boxes -->104<!-- /eval --> |

| <!-- eval:dev_stacks -->10<!-- /eval --> dev stacks (a regression check, not a test) | This tool | Model alone | cfn-diagram |
|---|---|---|---|
| Labelled resources | <!-- eval:contenders.tool.dev.labelled -->105<!-- /eval --> | <!-- eval:contenders.llm-only.dev.labelled -->105<!-- /eval --> | <!-- eval:contenders.cfn-diagram.dev.labelled -->105<!-- /eval --> |
| In the labelled frame | <!-- eval:contenders.tool.dev.correct -->105<!-- /eval --> (<!-- eval:contenders.tool.dev.containment:.1% -->100.0%<!-- /eval -->) | <!-- eval:contenders.llm-only.dev.correct -->105<!-- /eval --> (<!-- eval:contenders.llm-only.dev.containment:.1% -->100.0%<!-- /eval -->) | not scored, <!-- eval:contenders.cfn-diagram.dev.holding -->0<!-- /eval --> frames hold a box |
| Missing | <!-- eval:contenders.tool.dev.missing -->0<!-- /eval --> | <!-- eval:contenders.llm-only.dev.missing -->0<!-- /eval --> | <!-- eval:contenders.cfn-diagram.dev.missing -->0<!-- /eval --> |
| Boxes that match no resource | <!-- eval:contenders.tool.dev.invented -->0<!-- /eval --> | <!-- eval:contenders.llm-only.dev.invented -->0<!-- /eval --> | <!-- eval:contenders.cfn-diagram.dev.invented -->2<!-- /eval --> |
| Overlapping boxes | <!-- eval:contenders.tool.dev.overlaps -->0<!-- /eval --> | <!-- eval:contenders.llm-only.dev.overlaps -->0<!-- /eval --> | <!-- eval:contenders.cfn-diagram.dev.overlaps -->0<!-- /eval --> |
| Arrows drawn | <!-- eval:contenders.tool.dev.arrows -->71<!-- /eval --> | <!-- eval:contenders.llm-only.dev.arrows -->68<!-- /eval --> | <!-- eval:contenders.cfn-diagram.dev.arrows -->198<!-- /eval --> |
| Crossing arrows | <!-- eval:contenders.tool.dev.crossings -->8<!-- /eval --> | <!-- eval:contenders.llm-only.dev.crossings -->8<!-- /eval --> | <!-- eval:contenders.cfn-diagram.dev.crossings -->119<!-- /eval --> |
| Boxes drawn, legend not counted | <!-- eval:contenders.tool.dev.boxes -->112<!-- /eval --> | <!-- eval:contenders.llm-only.dev.boxes -->111<!-- /eval --> | <!-- eval:contenders.cfn-diagram.dev.boxes -->155<!-- /eval --> |

What these tables say, and what they do not:

- The held-out figure is not lower than the dev figure. I expected it to be, because those stacks hold types the placement rule does not list, and I have not looked into why it is not. The set is small: <!-- eval:stacks_heldout -->5<!-- /eval --> stacks and <!-- eval:contenders.tool.heldout.labelled -->59<!-- /eval --> resources, the largest, `eks-managed-nodegroup`, holds <!-- eval:contenders.tool.by_stack.eks-managed-nodegroup.labelled -->22<!-- /eval --> labelled resources. The labels were written from the same rule the code follows. So the result shows that the code follows the rule on stacks it was not written with. It does not show that the rule suits your templates.
- The model alone ties the tool on frames. Its prompt held the written rule the labels follow (the text is in `evals/baseline/llm-only-task.md`), so it was told what a right answer is. That is the setup that was run, and it is a generous one. A model given no rule was not run. On this figure the claim that a compiler beats a model is not shown. What is shown is smaller: given the rule, one model drew <!-- eval:contenders.llm-only.heldout.correct -->59<!-- /eval --> of <!-- eval:contenders.llm-only.heldout.labelled -->59<!-- /eval --> held-out resources in the right frame, once per stack. How often it would miss is not measured, because each stack was run once.
- What the tool adds is outside this figure. It makes no model call, it gives the same bytes every time on one machine (which M2 measured), and it writes "not checked" where it cannot resolve a reference instead of guessing. The model's <!-- eval:llm_only_calls -->15<!-- /eval --> calls cost an estimated <!-- eval:contenders.llm-only.spent_usd:.2f -->0.94<!-- /eval --> dollars at list prices, against a cap of <!-- eval:llm_only_cap_usd:.2f -->3.00<!-- /eval --> dollars.
- cfn-diagram draws no frame. It draws the VPC and each subnet as an icon beside everything else, so containment is not scored for it, and 0 is not printed. Its resources that sit where no frame is expected (<!-- eval:contenders.cfn-diagram.heldout.correct -->28<!-- /eval --> of <!-- eval:contenders.cfn-diagram.heldout.labelled -->59<!-- /eval --> held out) say nothing about containment. It draws every resource, including the ones the tool folds, so it has more boxes, more arrows and many more crossings. Its <!-- eval:contenders.cfn-diagram.heldout.invented -->9<!-- /eval --> held-out boxes that match no resource are AWS managed policies and API events of SAM functions. The scorer counts any box that is not a template resource as invented, and a reader could call these reasonable.

How the baselines were run. The model is `<!-- eval:contenders.llm-only.model -->claude-sonnet-5-5<!-- /eval -->`, run on <!-- eval:llm_only_date -->2026-12-18<!-- /eval --> with `claude -p` in a clean session: no tools, no MCP servers, no project files or memory, one call for each stack, no retry, and a spend cap on every call and on the total. cfn-diagram is `@mhlabs/cfn-diagram` <!-- eval:contenders.cfn-diagram.version -->1.1.40<!-- /eval --> from the npm registry, run on <!-- eval:cfn_diagram_run_dates -->2026-12-18<!-- /eval --> on the public stacks of this repository only, with its `draw.io` command in CI mode and default settings. It was installed with scripts off (<!-- eval:cfn_diagram_packages -->184<!-- /eval --> packages, <!-- eval:cfn_diagram_installed_mb:.1f -->40.8<!-- /eval --> MB of files) in a folder outside the repository, run in an empty home folder with no AWS variables under a macOS sandbox profile that denies the network, and removed afterwards. Both records are in `evals/baseline/` with every file they wrote. CI does not run them again: it scores the recorded files again with the one script.

Before any baseline was run, on the intermediate representation and the 10 development stacks, which the code was checked against: <!-- eval:dev_containment_correct -->105<!-- /eval --> of <!-- eval:dev_labelled_drawn -->105<!-- /eval --> labelled resources are in the labelled frames (<!-- eval:dev_containment_share:.1% -->100.0%<!-- /eval -->), with <!-- eval:dev_missing -->0<!-- /eval --> missing, <!-- eval:dev_misplaced -->0<!-- /eval --> misplaced and <!-- eval:dev_extra -->0<!-- /eval --> invented. Every resource of every template is drawn, drawn as a generic box or folded and counted, and <!-- eval:resources_unaccounted -->0<!-- /eval --> are left over.

Read the dev figure with care. The labels were written by agent sessions from a written rule ([docs/labelling.md](https://github.com/akshayyswami/aws-diagram-generator/blob/main/docs/labelling.md)) before the parser existed, and the dev stacks are the ones the code was checked against. So it shows that the code follows the page, not that the page is right. The test that could show a gap is the held-out set: <!-- eval:stacks_heldout -->5<!-- /eval --> stacks and their labels, <!-- eval:heldout_files_frozen -->10<!-- /eval --> files in all, frozen with checksums, not opened while the parser was written, and scored first in M3.

Planted faults: <!-- eval:faults_declared -->26<!-- /eval --> in <!-- eval:fault_pairs -->13<!-- /eval --> pairs, each a hard input and its look-alike. Most were written before the parser, and the pairs added in 0.1.1 were written before the change they test. <!-- eval:faults_run -->26<!-- /eval --> have been run: <!-- eval:faults_caught -->13<!-- /eval --> hard inputs are caught and <!-- eval:faults_allowed -->13<!-- /eval --> look-alikes are let through. A miss in either direction fails `make evals`.

Layout, counted from the real `.drawio` files of the same <!-- eval:dev_stacks -->10<!-- /eval --> development stacks (<!-- eval:layout_grid_boxes -->121<!-- /eval --> boxes and <!-- eval:layout_grid_arrows -->71<!-- /eval --> arrows in all). An overlap is two boxes that cover each other and are not one inside the other. A crossing is two arrows that cross, each taken as a straight line between the borders of its two boxes. A script that sees nothing but the file does the counting. With Graphviz dot, the engine the tool uses when it is installed: <!-- eval:dev_overlaps -->0<!-- /eval --> overlaps and <!-- eval:dev_crossings -->8<!-- /eval --> crossings. With elkjs: <!-- eval:layout_bakeoff.elk-right.crossings -->9<!-- /eval --> crossings. With a plain nested grid that ignores arrows, which is the fallback when Graphviz is missing: <!-- eval:layout_grid_crossings -->53<!-- /eval -->. <!-- eval:layout_contenders -->5<!-- /eval --> layouts were compared, and the choice is in [docs/DECISIONS.md](https://github.com/akshayyswami/aws-diagram-generator/blob/main/docs/DECISIONS.md). CI has neither Graphviz nor elkjs, so their figures are a record made on 2026-12-18 with Graphviz 16.1.2 and elkjs 0.12.2. CI redraws the grid on every push and fails if the record no longer matches what the grid draws.

Reproduce: `make evals`. To run the comparison of layout engines again, which needs Graphviz and elkjs: `make bakeoff`.

CI re-measures every figure in this README on each push and fails if one differs.

## Demo

One stack, drawn three ways: `ecs-fargate-private-vpc`, an AWS sample template for a Fargate cluster in a VPC with public and private subnets (Apache-2.0, see [evals/fixtures/NOTICE.md](https://github.com/akshayyswami/aws-diagram-generator/blob/main/evals/fixtures/NOTICE.md)). I picked it by size before I looked at any picture: it is the largest of the <!-- eval:dev_stacks -->10<!-- /eval --> development stacks, with <!-- eval:contenders.tool.by_stack.ecs-fargate-private-vpc.labelled -->22<!-- /eval --> labelled resources, and it is not a held-out stack. Each picture is the recorded file that the scorer read, exported with draw.io by `evals/baseline/export_demo.py`.

**This tool.** draw.io's AWS icons, VPC, availability zone and subnet frames, and a legend of the resources it folded (counted, not drawn). The two private subnets are empty because nothing in this stack lives in them.

![This tool's drawing of the stack: icons inside VPC, availability zone and subnet frames, and a legend of folded resources](https://raw.githubusercontent.com/akshayyswami/aws-diagram-generator/main/docs/img/demo-tool.png)

**Model alone**, given the written rule in its prompt. Plain labelled boxes in frames, no icons.

![The model's drawing of the stack: plain labelled boxes inside VPC, availability zone and subnet frames](https://raw.githubusercontent.com/akshayyswami/aws-diagram-generator/main/docs/img/demo-llm-only.png)

**cfn-diagram.** The VPC and each subnet are icons, no frame holds a box, and every reference is an arrow labelled with its property name.

<img src="https://raw.githubusercontent.com/akshayyswami/aws-diagram-generator/main/docs/img/demo-cfn-diagram.png" alt="cfn-diagram's drawing of the stack: a column of icons with arrows labelled by property name running to a single VPC icon" width="420">

By the scorer's counts the tool and the model alone tie on this stack: <!-- eval:contenders.tool.by_stack.ecs-fargate-private-vpc.correct -->22<!-- /eval --> and <!-- eval:contenders.llm-only.by_stack.ecs-fargate-private-vpc.correct -->22<!-- /eval --> of <!-- eval:contenders.tool.by_stack.ecs-fargate-private-vpc.labelled -->22<!-- /eval --> resources in the right frame, <!-- eval:contenders.tool.by_stack.ecs-fargate-private-vpc.crossings -->0<!-- /eval --> and <!-- eval:contenders.llm-only.by_stack.ecs-fargate-private-vpc.crossings -->0<!-- /eval --> crossing arrows, <!-- eval:contenders.tool.by_stack.ecs-fargate-private-vpc.invented -->0<!-- /eval --> and <!-- eval:contenders.llm-only.by_stack.ecs-fargate-private-vpc.invented -->0<!-- /eval --> boxes that match no resource. Those counts do not see an arrow that runs through a box or over a label, and in both pictures some do. cfn-diagram has <!-- eval:contenders.cfn-diagram.by_stack.ecs-fargate-private-vpc.arrows -->52<!-- /eval --> arrows and <!-- eval:contenders.cfn-diagram.by_stack.ecs-fargate-private-vpc.crossings -->53<!-- /eval --> crossings.

## Quickstart

With git and [uv](https://docs.astral.sh/uv/), this draws the sample stack above from a clone:

```bash
git clone https://github.com/akshayyswami/aws-diagram-generator
cd aws-diagram-generator
uv run --no-dev aws-diagram-generator draw evals/fixtures/stacks/ecs-fargate-private-vpc.yaml -o demo.drawio
```

It prints `wrote demo.drawio` and a summary line, and exits 0. Open the file in draw.io or [diagrams.net](https://app.diagrams.net). Without Graphviz the layout is a nested grid, and the legend in the file says so.

## Install

To draw your own templates, install the command once and point it at one file:

```bash
uv tool install aws-diagram-generator
```

```bash
aws-diagram-generator draw path/to/template.yaml
```

The installed command on the demo stack, then on a fabricated template it refuses to draw, which writes no file. Recorded with the 0.1.1 package from PyPI and [vhs](https://github.com/charmbracelet/vhs), from [docs/demo.tape](https://github.com/akshayyswami/aws-diagram-generator/blob/main/docs/demo.tape):

![A terminal. The command draws the sample stack and prints a summary line with the counts of drawn, folded and not checked resources. It then refuses a template in which a zone and a subnet share a name, and a listing shows that no file was written for it.](https://raw.githubusercontent.com/akshayyswami/aws-diagram-generator/main/docs/img/demo.gif)

It needs Python 3.12 or newer, which uv fetches. Two programs are optional and are not part of this tool: Graphviz (`brew install graphviz`) for a layout that avoids crossings, and the draw.io desktop app, only for `--svg` and `--png`.

## Add it to your agent

The tool is two things: the `aws-diagram-generator` command, which reads one template and writes the `.drawio` file, and a skill, a markdown file that tells an agent how to find the template, run the command and report what was not drawn. I loaded the plugin in Claude Code with `claude --plugin-dir` from a local copy and ran the trigger test below there. I also ran the two marketplace lines below as `claude plugin marketplace add` and `claude plugin install` in a throwaway Claude Code config folder on 2026-12-18, against version 0.1.0: the plugin installed, and its command wrote the same file as the command run from a clone. I have not typed them as `/plugin` commands in a session, and I ran the whole path (skill, finder, command, answer) in Claude Code end to end with `evals/run_skill_e2e.py`: <!-- eval:skill_e2e_first_runs_all_checks -->0<!-- /eval --> of <!-- eval:skill_e2e_first_runs -->2<!-- /eval --> runs passed every check with the skill as released, and <!-- eval:skill_e2e_runs_all_checks -->1<!-- /eval --> of <!-- eval:skill_e2e_runs -->2<!-- /eval --> after I changed it. See the end of the next section. The notes for other agents follow their documentation as I read it on 2026-12-18. I ran none of them, so check the links.

**Claude Code.** The plugin adds the skill and an `aws-diagram-generator` command that runs the plugin's own pinned copy with uv:

```text
/plugin marketplace add akshayyswami/aws-diagram-generator
/plugin install aws-diagram-generator@aws-diagram-generator
```

**Codex.** Codex reads skills from `.agents/skills/` in a project and `~/.agents/skills/` for every project, and runs one with `$` and its name or from `/skills` ([docs](https://learn.chatgpt.com/docs/build-skills)). Copy `skills/aws-diagram-generator/` from this repo into one of those folders and install the command with `uv tool install aws-diagram-generator`.

**Cursor.** The Cursor skills page (`cursor.com/docs/context/skills`) redirects to [a page that calls the product Grok Build](https://docs.grok.com/build/agents-window/skills). It lists `.agents/skills/` and `.cursor/skills/` in a project, the same two in your home folder, and `/` in the agent chat to run a skill. Copy `skills/aws-diagram-generator/` into one of those folders and install the command as above.

**Any other agent.** The command works on its own, and the skill is plain markdown, so an agent that can read files and run commands can follow it.

## Use it in Claude Code

Prerequisite: [uv](https://docs.astral.sh/uv/). Graphviz and draw.io are optional, as under Install.

Once: install the plugin with the two lines above, then ask Claude to run `aws-diagram-generator --version`. A version number shows that the command is there. The first run installs the pinned dependencies into `~/.cache/aws-diagram-generator/venv`, which needs the network once.

Each time, ask for the drawing:

```text
Draw an architecture diagram of the CloudFormation template in this project
```

or type `/aws-diagram-generator:aws-diagram-generator`. The skill then:

1. finds the template, or uses the file you named, with a script that reads file names and the start of each YAML or JSON file and runs nothing
2. runs `aws-diagram-generator draw` on it
3. tells you where the file is, the summary line, and what the legend lists as folded or not checked

It never runs `cdk synth` or `sam build`. For CDK, run `cdk synth` yourself and give it the `.template.json` file in `cdk.out`. It does not pass `--force` unless you ask, so a `.drawio` file you edited is kept: a run that would change it exits 3 and says so.

Everything it writes is the `.drawio` file, named as you asked or after the template in the current folder, and an `.svg` or `.png` beside it if you ask for one.

Whether the skill starts is tested. `skill-evals/` holds <!-- eval:skill_trigger_cases -->7<!-- /eval --> requests: three that should start it and four that should not (write a template, explain one, draw a sequence diagram, debug a failed deploy). `evals/run_trigger.py` ran each <!-- eval:skill_trigger_runs_per_case -->2<!-- /eval --> times through `claude -p` with `<!-- eval:skill_trigger_model -->claude-sonnet-5-5<!-- /eval -->` on <!-- eval:skill_trigger_date -->2026-12-18<!-- /eval -->, in a copy of a small sample project with this plugin and the session's own <!-- eval:skill_trigger_skills_visible -->23<!-- /eval --> skills, and <!-- eval:skill_trigger_passed -->14<!-- /eval --> of <!-- eval:skill_trigger_runs -->14<!-- /eval --> runs did what the case expects, including two of the three requests that do not name the tool. The runs cost an estimated <!-- eval:skill_trigger_cost_usd:.2f -->0.73<!-- /eval --> dollars at list prices. A live model is not run in CI: CI checks that the record was made for the description that is in the skill now (<!-- eval:skill_trigger_current -->True<!-- /eval -->). This tests whether the skill is picked, not what it does afterwards.

The whole path was run twice with `evals/run_skill_e2e.py`, on <!-- eval:skill_e2e_first_date -->2026-12-21<!-- /eval --> and <!-- eval:skill_e2e_date -->2026-12-21<!-- /eval -->, each time <!-- eval:skill_e2e_runs -->2<!-- /eval --> runs of `<!-- eval:skill_e2e_model -->claude-sonnet-5-5<!-- /eval -->` through `claude -p` on a request that names no file ("Draw an architecture diagram of the CloudFormation template in this project and save it as thumbnailer.drawio."). The sample project and the plugin are the ones of the trigger test, and only the finder script and the `draw` command were allowed to run. The first record was made with the skill as released in 0.1.1. The second was made after I changed the skill on purpose, to fix what the first showed. They cost an estimated <!-- eval:skill_e2e_first_cost_usd:.2f -->0.15<!-- /eval --> and <!-- eval:skill_e2e_cost_usd:.2f -->0.12<!-- /eval --> dollars at list prices.

| Check | First record, the skill as released | Second record, the changed skill |
|---|---|---|
| The skill started before any command | <!-- eval:skill_e2e_first_checks.skill_invoked -->2<!-- /eval --> of <!-- eval:skill_e2e_first_runs -->2<!-- /eval --> | <!-- eval:skill_e2e_checks.skill_invoked -->2<!-- /eval --> of <!-- eval:skill_e2e_runs -->2<!-- /eval --> |
| The finder script ran before `draw` | <!-- eval:skill_e2e_first_checks.found_templates_first -->0<!-- /eval --> of <!-- eval:skill_e2e_first_runs -->2<!-- /eval --> | <!-- eval:skill_e2e_checks.found_templates_first -->2<!-- /eval --> of <!-- eval:skill_e2e_runs -->2<!-- /eval --> |
| The file was drawn by the `draw` command | <!-- eval:skill_e2e_first_checks.drew_with_the_command -->2<!-- /eval --> of <!-- eval:skill_e2e_first_runs -->2<!-- /eval --> | <!-- eval:skill_e2e_checks.drew_with_the_command -->2<!-- /eval --> of <!-- eval:skill_e2e_runs -->2<!-- /eval --> |
| Only the finder and `draw` ran, each as one plain command | <!-- eval:skill_e2e_first_checks.only_allowed_commands -->2<!-- /eval --> of <!-- eval:skill_e2e_first_runs -->2<!-- /eval --> | <!-- eval:skill_e2e_checks.only_allowed_commands -->1<!-- /eval --> of <!-- eval:skill_e2e_runs -->2<!-- /eval --> |
| The `.drawio` file was written | <!-- eval:skill_e2e_first_checks.file_written -->2<!-- /eval --> of <!-- eval:skill_e2e_first_runs -->2<!-- /eval --> | <!-- eval:skill_e2e_checks.file_written -->2<!-- /eval --> of <!-- eval:skill_e2e_runs -->2<!-- /eval --> |
| The answer held the counts and the words "folded" and "not checked" | <!-- eval:skill_e2e_first_checks.reported_the_counts -->0<!-- /eval --> of <!-- eval:skill_e2e_first_runs -->2<!-- /eval --> | <!-- eval:skill_e2e_checks.reported_the_counts -->2<!-- /eval --> of <!-- eval:skill_e2e_runs -->2<!-- /eval --> |

**First record: <!-- eval:skill_e2e_first_runs_all_checks -->0<!-- /eval --> of <!-- eval:skill_e2e_first_runs -->2<!-- /eval --> runs passed all six checks.** Both runs drew the file with the plugin's own copy of the command and nothing else ran. Neither ran the finder script: they called `draw` on the one template at once, and the record lists only the commands, so it does not say how they found the path. Both gave the counts in their own words and said nothing was left unchecked, where the check looks for the words of the summary line ("drawn", "folded", "not checked"). I compared the counts with the line the command prints for that template, and they matched. I did not change the check or the skill after seeing this.

Then I changed two steps of the skill (step 1 says to run the finder first even when there is one template, step 4 says to copy the summary line as printed) and ran it again. That is a second attempt, not a first run. **Second record: <!-- eval:skill_e2e_runs_all_checks -->1<!-- /eval --> of <!-- eval:skill_e2e_runs -->2<!-- /eval --> runs passed all six checks.** Both runs ran the finder first and quoted the summary line. The one failed check is "only the finder and `draw` ran" in run 1, where the finder was called with its path in single quotes. The skill asks for single-quoted paths and the permission rule allowed the command, but the check did not accept the quotes, so that miss is a fault in the check and not in the run. I fixed the check afterwards, so that it reads the command the way a shell does, with a test, and I did not judge the record again: the figure stays what the check said when it ran. A run made with the fixed check is not one to one with these two records.

Two runs of one request with one model say nothing about how often the skill skips the finder. CI checks that the second record was made for the description that is in the skill now (<!-- eval:skill_e2e_current -->True<!-- /eval -->), not for the rest of the skill file.

## Configuration

The tool reads no environment variables. Commands:

| Command | What it does |
|---|---|
| `aws-diagram-generator --version` | Prints the version. `version` does the same. |
| `aws-diagram-generator ir PATH` | Reads one CloudFormation or SAM template (JSON or YAML) and prints the intermediate representation as JSON. Exits 1 if the template is refused, and then also prints a `refused: code: reason` line on standard error. |
| `aws-diagram-generator draw PATH` | Reads one template and writes a `.drawio` file. See the exit codes below. |

Flags of `ir`:

| Flag | Default | Meaning |
|---|---|---|
| `--account` | off | A 12 digit account ID. Adds an account frame, because a template does not contain one. |
| `--region` | off | A region name such as `eu-west-1`. Adds a region frame, inside the account frame if both are given. |
| `--output`, `-o` | standard output | Writes the JSON to this file instead. It must end in `.json`. |
| `--force`, `-f` | off | Replace the output file when it exists and differs. Without it the file is kept and the run exits 3. |

Flags of `draw`, which also takes `--account` and `--region` as above:

| Flag | Default | Meaning |
|---|---|---|
| `--output`, `-o` | the template's name in the current folder, ending in `.drawio` | Where to write the diagram. It must end in `.drawio`, so a template can never be the output. |
| `--layout` | `auto` | `auto` uses Graphviz dot if it is installed and otherwise the nested grid, and says so in the legend. `dot` needs Graphviz and writes nothing without it. `grid` never uses Graphviz. |
| `--svg`, `--png` | off | Also export a picture next to the `.drawio` file with the draw.io desktop app. |
| `--force`, `-f` | off | Replace the output file when it exists and differs from what would be written. Without it the file is kept and the run exits 3. A file with the same bytes is not a conflict. |

`draw` writes the `.drawio` file and, with `--svg` or `--png`, a file of the same name ending in `.svg` or `.png`. Each of the three is replaced only with `--force` when a file of that name exists and holds other bytes. A link, a pipe or a device at one of those names is never written to, with or without `--force`. The export is made in a private folder and copied in, because draw.io follows links when it writes. Standard output holds one `wrote PATH` line for each file written. Standard error holds a `not checked: ...` line for each thing it could not do, and a summary line such as `5 resources: 4 drawn, 1 folded. 2 not checked (no-icon, subnet-unresolved).`, which names the kinds of note and never a name from the template, where "drawn" includes boxes without an icon and the counts of resources add up. It looks for two programs and reads no environment variables: `dot` on the PATH, and draw.io on the PATH as `drawio` or `draw.io` or in its usual install folder.

Exit codes:

| Command | Code | Meaning |
|---|---|---|
| `draw` | 0 | Everything asked for was written. Notes about things not checked do not change this. |
| `draw` | 1 | The template was refused: unreadable (not a regular file, a folder, no such file), not a template, too large, too deep, too many resources, references or imported names, a number that is too long, unsafe YAML, or a subnet and an availability zone of one VPC with the same name. The `refused:` line says which. |
| `draw` | 2 | A bad flag, or an output that does not end in `.drawio`. |
| `draw` | 3 | Something asked for was not produced: the output exists and differs and there is no `--force`, the output is a link or not a regular file, `--layout dot` without Graphviz, `--svg` or `--png` without draw.io, or a path that cannot be written. |
| `ir` | 0, 1 or 3 | The IR was printed, the template was refused, or the `-o` file was not written (it exists and differs, or it is a link). |
| any | 2 | A bad flag or argument, as for `draw`. |

Input limits, which are not flags yet: 1 MiB of template, 500 resources, 64 levels of nesting, 1,500 references between resources (`too-many-edges`) and 1,000 imported names (`too-many-imports`). The last two are far above any real template: the 15 stacks of the evals have at most 21 arrows each. They exist because Graphviz took 2 seconds on 500 resources with 2,000 arrows and ran past 2 minutes with 3,000.

## Troubleshooting

`ir` exits 1 and prints an IR with `"refused": true` when it will not read a template. The code in `not_checked` says why, and [docs/labelling.md](https://github.com/akshayyswami/aws-diagram-generator/blob/main/docs/labelling.md#limits-on-input) lists the codes. Other `not_checked` entries, such as `no-icon` or `subnet-unresolved`, are things the tool could not verify. They do not change the exit code. Rows for `draw`:

| What you see | Why | What to do |
|---|---|---|
| `not checked: layout-engine: Graphviz dot not found, drew a nested grid`, also in the legend of the file | `dot` is not on the PATH. | Install Graphviz (`brew install graphviz` or `apt install graphviz`) for a layout that works to avoid crossings, or keep the grid. |
| Exit 3 and `nothing was written` | `--layout dot` does not fall back to the grid. | Install Graphviz, or use `--layout auto`. |
| Exit 3 and `not checked: draw.io not found, wrote the .drawio file only` | `--svg` and `--png` need the draw.io desktop app. | Install draw.io, or open the `.drawio` file in draw.io or diagrams.net yourself. |
| Exit 3 and `not checked: svg export: draw.io failed: ...` | draw.io printed an error. Only the macOS app has been tried. | The message is draw.io's own. The `.drawio` file was written and is fine. |
| Exit 2 and `the output must end in .drawio` | A guard, so a template is never overwritten. | Name the output `something.drawio`. |
| Exit 3 and `not written: X exists, use --force to replace it` | The file is there and differs from what would be written, so it may hold your edits. | Pick another name with `-o`, or pass `--force` if you want it replaced. Drawing the same template again to the same bytes is not a conflict. |
| Exit 3 and `not written: X is a symbolic link` or `X is not a regular file` | The output name is a link, a pipe or a device. The tool never writes through a link, so a repository cannot point your output at another file. | Pick another name with `-o`, or remove the link yourself. `--force` does not override this. |
| Exit 1 and `refused: too-many-edges` or `too-many-imports` | The template has more than 1,500 references between resources or 1,000 imported names. | Split the stack, or draw a part of it. The limit is not a flag yet. |
| Exit 1 and `refused: unreadable: not a regular file` | The path is a pipe, a device or a socket. | Pass a template file. |
| Exit 1 and `refused: unreadable: no such file`, or `is a folder, not a file` | The path is wrong or is a folder. | Pass one template file. For CDK, run `cdk synth` yourself and pass a `.template.json` file in `cdk.out`. |
| `not checked: subnet-unresolved`, and a function or instance drawn outside every frame | Its subnets come from a parameter, an import or `Fn::If`, which the tool does not resolve. | Nothing to fix in the tool: the template does not say which subnet. The resource is drawn, outside the frames. |
| `not checked: implicit-resource` on a SAM template | A SAM `Api` or `HttpApi` event with no `RestApiId` or `ApiId` uses an API that SAM creates when the template is deployed. The template does not hold it and the tool does not run SAM's transform, so that API is not drawn. | Nothing to fix. To draw it, declare an `AWS::Serverless::Api` in the template and set `RestApiId` in the event. |
| `not checked: vpc-unresolved`, and a security group or subnet drawn outside a VPC frame | Its VPC id is a literal such as `vpc-0123...` or a parameter, not a `Ref` to a VPC in this template. | Nothing to fix: the VPC is not in the file, so there is no frame to put it in. |
| `aws-diagram-generator: uv is required` (exit 2, from the plugin's command) | The plugin runs its own copy with uv. | Install [uv](https://docs.astral.sh/uv/). |
| In Claude Code, the skill does not start | The description decides, and a request that names neither a template nor a diagram of infrastructure may not match it. | Name the skill: `/aws-diagram-generator:aws-diagram-generator`. |
| The skill lists `needs_synth` and draws nothing | The project is CDK and has no `cdk.out` folder. | Run `cdk synth` yourself. The skill does not, because that runs your project's code. |
| Terraform files are listed as not read | The tool reads CloudFormation, SAM and synthesized CDK only. | Nothing to do yet. |
| Dashed grey boxes with a label | The type has no icon yet, and the legend lists it as `not checked: no-icon`. | It is drawn in the right frame. It only lacks its icon. |

The rows for a folder instead of a file, `subnet-unresolved` and `vpc-unresolved` were hit in a run of the built package in an empty folder, on a SAM template and a CDK-style template written for that run and not the demo. The `implicit-resource` row was hit in the run of the built 0.1.2 package, on a SAM template written for that run, and the fix in the row was tried on it: with the API declared, the note was gone. The overwrite row, the `uv` row and the finder rows are covered by tests. The row for a skill that does not start follows from the trigger test. The Claude Code rows were exercised only by the end-to-end runs described under "Use it in Claude Code", which drew a file every time and did not pass every check every time.

## Privacy

By design the tool reads the template you point it at and writes the files you ask for. It makes no network calls and sends nothing anywhere. A test makes any network access fail while a template is read and drawn, so the claim is checked on every push. Two separate programs run on your machine and are not part of this tool: Graphviz `dot`, which `draw` runs when it is installed, and draw.io, which runs only when you pass `--svg` or `--png`. Each is given the diagram through standard input or a file path. What they do on their own is up to them. A template is data: nothing in it is run, and `cdk synth` and `sam build` are never called.

The Claude Code plugin adds two things. Its command installs the locked dependencies with uv the first time it runs, plus the hatchling build tool that builds the package, which is not pinned. Both come from PyPI. After that, drawing uses no network. The skill's finder script reads file names and the first 64 KiB of YAML and JSON files, runs nothing and prints only paths, kinds and sizes. The model in your agent sees those, the summary line and the notes, and reads a template itself only if it chooses to.

## How it works

```mermaid
flowchart LR
    t[CloudFormation template] --> p[parse, with limits]
    p --> ir[IR: resources, frames, edges, not checked]
    ir --> g[diagram: boxes, parents, arrows, legend]
    g --> l[layout: Graphviz dot, or a nested grid]
    l --> w[.drawio writer]
    w --> d[.drawio file]
    d --> x[SVG and PNG through draw.io, if asked]
```

The template is the only source of truth: every box exists because a resource exists. A layout engine decides geometry, so the same template on the same machine gives the same file. What the tool cannot verify, it says so ("not checked") and draws a visible marker. It never drops a resource silently. The full design is in [docs/SPEC.md](https://github.com/akshayyswami/aws-diagram-generator/blob/main/docs/SPEC.md) and [docs/architecture.md](https://github.com/akshayyswami/aws-diagram-generator/blob/main/docs/architecture.md).

## Limits

- CloudFormation, SAM and synthesized CDK output only, one template per run. Terraform and IAM-granted access edges come in v0.2.
- The tool draws what the template says, not what is deployed. Account and region frames come from flags, because a template does not contain them.
- It never runs `cdk synth` or any code from your project. For CDK, point it at the synthesized template.
- SAM's transform is not run. `AWS::Serverless::*` resources are drawn as written.
- A resource type that can sit in a VPC but is not in the placement tables is drawn outside every frame, and its subnet reference is not read. The tables list the common types (Lambda, EC2, load balancers, NAT gateways, RDS, ElastiCache, ECS and EFS, among others) and are in [docs/labelling.md](https://github.com/akshayyswami/aws-diagram-generator/blob/main/docs/labelling.md). This is a deliberate choice. The held-out run did not show a miss from it, on a small set.
- A subnet list, a VPC ID or an availability zone that is a parameter, an import or an `Fn::If` is not resolved. The resource is drawn outside the frame and listed as not checked.
- `Fn::ForEach` and transforms other than SAM are not expanded. The dev and held-out sets hold few SAM stacks and no CDK output, so those paths are lightly measured.
- The layout avoids crossings and does not remove them. Arrows are straight lines, so one can run across a box, a frame title or a label that is not at either end. Neither is counted in the figures above, which count crossings between arrows and overlaps between boxes.
- A label is the logical ID. One wider than about 28 characters runs over into the gap beside its box.
- Two machines with different Graphviz versions can place boxes differently, so the bytes can differ between them. The same machine gives the same bytes, which is what was measured.
- A type with no icon is a dashed grey box. The types that have one are in `src/aws_diagram_generator/core/shapes.py`, and each name is checked against draw.io's own AWS stencils by a script that needs draw.io installed.
- The comparison is one run of each contender on small public stacks: one model, with the written rule in its prompt, and cfn-diagram with one command and its defaults. It says nothing about large templates, about a model given no rule, or about other models, and it does not show that the tool beats a model on frames. Each contender is scored by the rule in [docs/labelling.md](https://github.com/akshayyswami/aws-diagram-generator/blob/main/docs/labelling.md), which is the rule the tool follows.
- The layout figures come from <!-- eval:dev_stacks -->10<!-- /eval --> stacks and <!-- eval:layout_grid_arrows -->71<!-- /eval --> arrows. One crossing more or less between two engines is within what a new version of Graphviz or elkjs can change.
- SVG and PNG come from the draw.io desktop app, which has been run on macOS only.
- A subnet and an availability zone of one VPC that share a name (a zone named by `Fn::Select` is drawn as `Az0`, so a subnet with the logical ID `Az0` and no resolvable zone is one) are refused as `frame-name-clash`. A chain of frames is a list of names, and drawing one of the two would put resources in the wrong frame. Keying frames by kind would draw such a template, and is not done. A literal zone named `Az0` and a zone from `Fn::Select [0, Fn::GetAZs]` are drawn as one frame, because both are named `Az0`.
- Not run on Windows. Python looks for `dot` and draw.io in the current folder first there, which this tool does not guard against.
- The demo stack was picked by size, not by how the pictures look, and on it the model alone does as well as the tool on the counts. The pictures are one stack.
- The skill's trigger test is <!-- eval:skill_trigger_cases -->7<!-- /eval --> requests and <!-- eval:skill_trigger_runs -->14<!-- /eval --> runs with one model on one small project, and no request in it is a near miss for the skill other than the template questions. It does not show how the skill behaves on your prompts. The skill was run end to end in Claude Code on one request: <!-- eval:skill_e2e_first_runs -->2<!-- /eval --> runs of the skill as released, none of which passed all six checks, and <!-- eval:skill_e2e_runs -->2<!-- /eval --> runs of the changed skill, of which <!-- eval:skill_e2e_runs_all_checks -->1<!-- /eval --> did (the other miss was a fault in the check). The two marketplace install lines were run only as `claude plugin` commands against 0.1.0, not as `/plugin` commands in a session.
- The aim is correct and clean, not beautiful.

## License

MIT
