# aws-diagram-generator

**Architecture diagrams compiled from your infrastructure code, not imagined by a model.**

[![CI](https://github.com/akshayyswami/aws-diagram-generator/actions/workflows/ci.yml/badge.svg)](https://github.com/akshayyswami/aws-diagram-generator/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A command line tool and agent skill that draws AWS architecture diagrams from CloudFormation templates as editable draw.io files, with VPC, availability zone and subnet frames, and the same picture every time for the same template. CDK works from the synthesized template and SAM templates are read as written.

> Status: pre-alpha. Nothing is built yet. This repository holds the plan, the planted faults and the evals that the code will be measured against.

Not affiliated with Amazon Web Services or diagrams.net (draw.io). The tool refers to draw.io's own AWS shape library by name and bundles no icons.

## The number

Not measured yet.

What will be measured: of all the resources in a set of public CloudFormation stacks, the share that end up in the right frame of the `.drawio` file (VPC, availability zone, subnet, or none). Missing and misplaced resources both count against. Next to it: boxes that match no resource, overlapping boxes and crossing arrows.

What it will be compared with: the same model asked to write the `.drawio` file directly, and cfn-diagram, each run once on the same stacks with the settings written down. The stacks are 10 used while building and 5 held out and scored once.

What exists today: <!-- eval:faults_declared -->20<!-- /eval --> planted faults in <!-- eval:fault_pairs -->10<!-- /eval --> pairs, each a hard input and its look-alike, written before any parser. <!-- eval:stacks_labeled -->0<!-- /eval --> stacks are labelled and <!-- eval:faults_run -->0<!-- /eval --> faults have been run, because there is no parser yet.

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

The tool reads no environment variables and has no flags yet. `aws-diagram-generator version` prints the version.

## Troubleshooting

Nothing to troubleshoot yet.

## Privacy

By design the tool reads the template you point it at and writes the files you ask for. It makes no network calls and sends nothing anywhere. A test that fails on any network access arrives with the parser in M1.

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
- The aim is correct and clean, not beautiful.

## License

MIT
