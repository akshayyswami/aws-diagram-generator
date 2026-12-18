# Architecture

The parser and the IR exist (M1). The layout and the writer exist (M2). The scorer that reads only the file, and the baselines it scores, are M3.

```mermaid
flowchart LR
    t[CloudFormation template] --> p[parse, with limits]
    p --> ir[IR: resources, frames, edges, not checked]
    ir --> g[diagram: boxes, parents, arrows, legend]
    g --> l[layout: Graphviz dot, or the nested grid]
    l --> w[.drawio writer]
    w --> d[.drawio file]
    d --> x[SVG and PNG through draw.io, if asked and installed]
    d --> s[evals scorer: reads only the .drawio file]
```

The IR is the one object every stage shares. A resource in the IR is drawn, folded (with a reason) or a generic box, and the IR counts all three so nothing is lost without a trace. Every "not checked" reason is data in the IR, not a log line, so the writer can draw it and the evals can count it.

The scorer sits outside the pipeline on purpose. It reads the `.drawio` file and the hand-written labels and nothing else, so the tool, the LLM-only baseline and cfn-diagram are all scored by the same code.

## Rules

- `core/` is pure logic: no network, no disk, no model calls. It never imports from `adapters/`.
- `adapters/` does all I/O and is passed into `core/`. That is what keeps unit tests and evals cheap. The Graphviz and draw.io calls live here.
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
| `diagram.py` | The IR as something to draw: boxes with a parent, arrows and the legend text. No positions. |
| `shapes.py` | Which draw.io AWS stencil and colour each known type gets, and the look of each frame. |
| `layout.py` | The nested grid, the slot of a box (icon and label) and the least width of a frame title. |
| `dot.py` | The DOT text to send to Graphviz and the JSON to read back. No text from the template goes into it. |
| `drawio.py` | The writer: a diagram and its rectangles to an uncompressed `.drawio` file. Labels are plain text. |

`adapters/safe_io.py` opens files without following links or waiting on pipes, reads the type from the open file, and decides whether an output may be written (never through a link or onto a pipe, and not over a different file without `--force`). `adapters/files.py` reads a file through it up to the size cap plus one byte and hands the bytes to `build_ir`. `adapters/graphviz.py` runs `dot` (no shell, a time limit, a fixed argument list), `adapters/drawio_cli.py` runs the draw.io desktop program for SVG and PNG, and `adapters/draw.py` ties them together for the `draw` command: it picks the engine, falls back to the grid with a visible note, and returns an exit code.

The Claude Code plugin sits beside the package, not inside it: `skills/aws-diagram-generator/` holds the skill and `scripts/find_templates.py` (standard library only, reads files and runs nothing), and `bin/aws-diagram-generator` is a shell wrapper that installs this project from its lock file and starts `python -I -m aws_diagram_generator`. Neither is imported by the package.

The eval harness in `evals/harness/` runs the planted faults, scores the dev stacks against the labels, checks the frozen held-out files, and draws the dev stacks. It never parses a held-out stack.

| Harness module | Job |
|---|---|
| `drawfile.py` | Reads a `.drawio` file with nothing but the file: refuses a DOCTYPE, checks the structure, counts overlaps and crossings. |
| `render.py` | Draws the dev stacks with a layout, reads each file back and checks it against the IR. |
| `layouts.py` | The contenders of the bake-off behind one interface: the grid, Graphviz, elkjs. |
| `winner.py` | The rule that picks the engine from the numbers. |
| `score.py` | The independent scorer: one file and its labels in, containment, missing, invented, overlaps and crossings out. The same code scores every contender. |
| `contenders.py` | Reads the records in `evals/baseline/` (`tool.json`, `llm-only.json`, `cfn-diagram.json`) and scores each recorded file again. Runs nothing. |
| `freeze.py` | Hashes the tool, the scorer and the task text, and says what changed since the freeze. |
| `llm_only.py`, `cfn_diagram.py` | How the two baselines are run: the command, the environment and the sandbox. They run nothing themselves. |

`evals/bakeoff/run.py` runs the bake-off, and `evals/baseline/layout-bakeoff.json` is its record.

The baselines are run by scripts in `evals/baseline/` (`run_tool.py`, `run_llm_only.py`, `run_cfn_diagram.py`, `record_freeze.py`). CI never runs them. Each leaves a record and the files it wrote, and `measure.py` scores those files again on every push. The model-only script spends model usage and needs a go. The held-out run is refused until the freeze exists, and happens once.
