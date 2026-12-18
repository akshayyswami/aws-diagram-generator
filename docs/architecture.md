# Architecture

Planned shape. M1 builds the parser and the IR, M2 the layout and the writer.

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
