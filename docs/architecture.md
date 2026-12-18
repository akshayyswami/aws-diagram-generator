# Architecture

Planned shape. The parser and the IR exist (M1). The layout, the writer and the scorer are M2 and M3.

```mermaid
flowchart LR
    t[CloudFormation template] --> p[parse, with limits]
    p --> ir[IR: resources, frames, edges, not checked]
    ir --> l[layout]
    l --> w[.drawio writer]
    w --> d[.drawio file]
    d --> s[evals scorer: reads only the .drawio file]
```

The IR is the one object every stage shares. A resource in the IR is drawn, folded (with a reason) or a generic box, and the IR counts all three so nothing is lost without a trace. Every "not checked" reason is data in the IR, not a log line, so the writer can draw it and the evals can count it.

The scorer sits outside the pipeline on purpose. It reads the `.drawio` file and the hand-written labels and nothing else, so the tool, the LLM-only baseline and cfn-diagram are all scored by the same code.

## Rules

- `core/` is pure logic: no network, no disk, no model calls. It never imports from `adapters/`.
- `adapters/` does all I/O and is passed into `core/`. That is what keeps unit tests and evals cheap. The layout engine call lives here.
- `cli.py` stays thin: parse, call `core/`, print. Logic that grows there moves to `core/`.
- Same input, same bytes. Sort by logical ID, never rely on dict or set order, no timestamps.
- Input is untrusted: size, depth and resource caps, a safe YAML loader, no project code is ever run.

## What is in `core/` today

| Module | Job |
|---|---|
| `limits.py` | The caps: bytes, nesting depth, resources. |
| `loader.py` | Bytes to a plain document, JSON or YAML. Refuses aliases, merge keys, duplicate keys, unknown tags and anything over a cap. Converts the short forms (`!Ref`) to the long ones. |
| `refs.py` | Finds `Ref`, `Fn::GetAtt`, `Fn::Sub` and `Fn::ImportValue` inside one resource. Iterative, so a deep template cannot overflow the stack. |
| `catalog.py` | The tables: known types, folded types, the properties that place a resource, the folded types that still give an arrow. A test compares them with `docs/labelling.md`. |
| `placement.py` | The chain of frames around each resource. Never guesses: what it cannot resolve becomes a "not checked" note. |
| `graph.py` | Arrows, external markers and cycles (an iterative strongly connected components search). |
| `build.py` | `build_ir(bytes)`: the one entry point. It accounts for every resource and sorts everything. |
| `model.py` | The IR and its canonical JSON. |

`adapters/files.py` reads a file up to the size cap plus one byte and hands the bytes to `build_ir`. The eval harness in `evals/harness/` runs the planted faults, scores the dev stacks against the labels and checks the frozen held-out files. It never parses a held-out stack.
