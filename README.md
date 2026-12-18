# aws-diagram-generator

**Architecture diagrams compiled from your infrastructure code, not imagined by a model.**

[![CI](https://github.com/akshayyswami/aws-diagram-generator/actions/workflows/ci.yml/badge.svg)](https://github.com/akshayyswami/aws-diagram-generator/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A command line tool and agent skill that draws AWS architecture diagrams from CloudFormation templates as editable draw.io files, with VPC, availability zone and subnet frames, and the same picture every time for the same template. CDK works from the synthesized template and SAM templates are read as written.

> Status: pre-alpha. The parser, the intermediate representation and the frame placement exist and are measured. There is no layout and no `.drawio` writer yet, so no diagram is drawn. `aws-diagram-generator ir` prints what the picture will be made from.

Not affiliated with Amazon Web Services or diagrams.net (draw.io). The tool refers to draw.io's own AWS shape library by name and bundles no icons.

## The number

What is measured: of all the labelled resources in a set of public CloudFormation stacks, the share that end up in the right frame (VPC, availability zone, subnet, or none). Missing and misplaced resources both count against. Next to it: boxes that match no resource, overlapping boxes and crossing arrows, which arrive with the layout in M2.

Today, on the intermediate representation and the 10 development stacks: <!-- eval:dev_containment_correct -->105<!-- /eval --> of <!-- eval:dev_labelled_drawn -->105<!-- /eval --> labelled resources are in the labelled frames (<!-- eval:dev_containment_share:.1% -->100.0%<!-- /eval -->), with <!-- eval:dev_missing -->0<!-- /eval --> missing, <!-- eval:dev_misplaced -->0<!-- /eval --> misplaced and <!-- eval:dev_extra -->0<!-- /eval --> invented. Every resource of every template is drawn, drawn as a generic box or folded and counted, and <!-- eval:resources_unaccounted -->0<!-- /eval --> are left over.

Read that figure with care. The labels were written by agent sessions from a written rule ([docs/labelling.md](docs/labelling.md)) before the parser existed, and the dev stacks are the ones the code was checked against. So it shows that the code follows the page, not that the page is right. The test that can show a gap is the 5 held-out stacks: <!-- eval:stacks_heldout -->5<!-- /eval --> stacks and their labels, <!-- eval:heldout_files_frozen -->10<!-- /eval --> files in all, are frozen with checksums, were not opened while the parser was written, and are scored once in M3. They include resource types the placement rule does not list, so a lower figure there is expected.

What it will be compared with in M3: the same model asked to write the `.drawio` file directly, and cfn-diagram, each run once on the same stacks with the settings written down.

Planted faults: <!-- eval:faults_declared -->20<!-- /eval --> in <!-- eval:fault_pairs -->10<!-- /eval --> pairs, each a hard input and its look-alike, written before the parser. <!-- eval:faults_run -->20<!-- /eval --> have been run: <!-- eval:faults_caught -->10<!-- /eval --> hard inputs are caught and <!-- eval:faults_allowed -->10<!-- /eval --> look-alikes are let through. A miss in either direction fails `make evals`.

Reproduce: `make evals`

CI re-measures every figure in this README on each push and fails if one differs.

## Demo

Side-by-side pictures of one stack, drawn by the model alone, by cfn-diagram and by this tool, arrive with M4.

## Quickstart

Coming with v0.1.

## Add it to your agent

Coming with M4, with the skill.

## Use it in Claude Code

Coming with M4.

## Configuration

The tool reads no environment variables. Commands:

| Command | What it does |
|---|---|
| `aws-diagram-generator version` | Prints the version. |
| `aws-diagram-generator ir PATH` | Reads one CloudFormation or SAM template (JSON or YAML) and prints the intermediate representation as JSON. Exits 1 if the template is refused. |

Flags of `ir`:

| Flag | Default | Meaning |
|---|---|---|
| `--account` | off | A 12 digit account ID. Adds an account frame, because a template does not contain one. |
| `--region` | off | A region name such as `eu-west-1`. Adds a region frame, inside the account frame if both are given. |
| `--output`, `-o` | standard output | Writes the JSON to this file instead. |

Input limits, which are not flags yet: 1 MiB of template, 500 resources, 64 levels of nesting.

## Troubleshooting

`ir` exits 1 and prints an IR with `"refused": true` when it will not read a template. The code in `not_checked` says why, and [docs/labelling.md](docs/labelling.md#limits-on-input) lists the codes. Other `not_checked` entries, such as `no-icon` or `subnet-unresolved`, are things the tool could not verify. They do not change the exit code. The full install-and-first-run table arrives with the first release.

## Privacy

By design the tool reads the template you point it at and writes the files you ask for. It makes no network calls and sends nothing anywhere. A test makes any network access fail while a template is read, so the claim is checked on every push. A template is data: nothing in it is run, and `cdk synth` and `sam build` are never called.

## How it works

```mermaid
flowchart LR
    t[CloudFormation template] --> p[parse, with limits]
    p --> ir[IR: resources, frames, edges, not checked]
    ir --> l[layout]
    l --> w[.drawio writer]
    w --> d[.drawio file]
```

The template is the only source of truth: every box exists because a resource exists. A layout engine decides geometry, so the same template gives the same file. What the tool cannot verify, it says so ("not checked") and draws a visible marker. It never drops a resource silently. The full design is in [docs/SPEC.md](docs/SPEC.md) and [docs/architecture.md](docs/architecture.md).

## Limits

Planned for v0.1:

- CloudFormation only, one template per run. Terraform and IAM-granted access edges come in v0.2.
- The tool draws what the template says, not what is deployed. Account and region frames come from flags, because a template does not contain them.
- It never runs `cdk synth` or any code from your project. For CDK, point it at the synthesized template.
- SAM's transform is not run. `AWS::Serverless::*` resources are drawn as written.
- A resource type that can sit in a VPC but is not in the placement tables is drawn outside every frame, and its subnet reference is not read. The tables list the common types (Lambda, EC2, load balancers, NAT gateways, RDS, ElastiCache, ECS and EFS, among others) and are in [docs/labelling.md](docs/labelling.md). This is a deliberate choice, and it is where the held-out figure is most likely to fall.
- A subnet list, a VPC ID or an availability zone that is a parameter, an import or an `Fn::If` is not resolved. The resource is drawn outside the frame and listed as not checked.
- `Fn::ForEach` and transforms other than SAM are not expanded. The dev and held-out sets hold few SAM stacks and no CDK output, so those paths are lightly measured.
- The aim is correct and clean, not beautiful.

## License

MIT
