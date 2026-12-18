"""Run the planted faults against the real tool and say which ones it got wrong.

How each key of `expect` is read is recorded in docs/DECISIONS.md. In short, the lists of codes,
ids and edges must equal what the tool reports, `drawn` as a list means those ids are drawn and as
a number means exactly that many boxes, and `exit`, `crash` and `hang` describe the run itself. A
key this runner does not know is a failure, so a typo cannot turn a fault into a pass.
"""

from __future__ import annotations

import json
import signal
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aws_diagram_generator.adapters.files import load_ir
from aws_diagram_generator.core.limits import Limits
from aws_diagram_generator.core.model import Ir

HANG_SECONDS = 10.0
LIMITS_FILE = "limits.json"

KNOWN_KEYS = frozenset(
    {
        "conditional",
        "container",
        "crash",
        "dropped",
        "drawn",
        "drawn_times",
        "edges",
        "exit",
        "external",
        "generic",
        "hang",
        "identical_bytes",
        "not_checked",
        "variants",
    }
)


class _Hang(BaseException):
    """Raised by the alarm so that a loop in the tool cannot stall the eval."""


@dataclass
class Run:
    """What happened when one template went through the tool."""

    name: str
    ir: Ir | None = None
    crashed: bool = False
    hung: bool = False


@dataclass
class Report:
    run: int = 0
    caught: int = 0
    allowed: int = 0
    failures: list[str] = field(default_factory=list)


@contextmanager
def _deadline(seconds: float) -> Iterator[None]:
    if threading.current_thread() is not threading.main_thread() or not hasattr(signal, "SIGALRM"):
        yield
        return

    def stop(_signum: int, _frame: object) -> None:
        raise _Hang

    previous = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _execute(path: Path, limits: Limits) -> Run:
    run = Run(path.name)
    try:
        with _deadline(HANG_SECONDS):
            run.ir = load_ir(path, limits)
    except _Hang:
        run.hung = True
    except Exception:
        run.crashed = True
    return run


def _limits(folder: Path) -> tuple[Limits, str | None]:
    path = folder / LIMITS_FILE
    if not path.is_file():
        return Limits(), None
    try:
        caps = json.loads(path.read_text(encoding="utf-8"))
        return Limits(**caps), None
    except (OSError, ValueError, TypeError) as error:
        return Limits(), f"{LIMITS_FILE} is not a set of caps ({type(error).__name__}: {error})"


def _ids(ir: Ir, *kinds: str) -> set[str]:
    return {r.id for r in ir.resources if r.kind in kinds}


def _edge_pairs(ir: Ir) -> set[tuple[str, str]]:
    return {(e.source, e.target) for e in ir.edges}


def _chain(ir: Ir, name: str) -> list[str] | None:
    for resource in ir.resources:
        if resource.id == name and resource.container is not None:
            return list(resource.container)
    return None


def _count(ir: Ir, name: str) -> int:
    return sum(1 for r in ir.resources if r.id == name and r.kind != "folded")


def _check_ir(key: str, wanted: Any, ir: Ir) -> str | None:
    """Return a message when this one template does not meet `key`, else None."""
    if key == "generic":
        found = sorted(_ids(ir, "generic"))
        return None if found == sorted(map(str, wanted)) else f"generic is {found}, wanted {wanted}"
    if key == "conditional":
        found = sorted(r.id for r in ir.resources if r.conditional)
        return (
            None
            if found == sorted(map(str, wanted))
            else f"conditional is {found}, wanted {wanted}"
        )
    if key == "external":
        found = sorted(x.name for x in ir.externals)
        return (
            None if found == sorted(map(str, wanted)) else f"external is {found}, wanted {wanted}"
        )
    if key == "edges":
        pairs = {(str(a), str(b)) for a, b in wanted}
        found_pairs = _edge_pairs(ir)
        return (
            None
            if found_pairs == pairs
            else f"edges are {sorted(found_pairs)}, wanted {sorted(pairs)}"
        )
    if key == "dropped":
        return None if len(ir.unaccounted) == wanted else f"dropped is {len(ir.unaccounted)}"
    if key == "drawn":
        shown = _ids(ir, "drawn", "generic")
        if isinstance(wanted, int):
            return (
                None if len(shown) == wanted else f"{len(shown)} boxes are drawn, wanted {wanted}"
            )
        absent = sorted(str(name) for name in wanted if str(name) not in shown)
        return None if not absent else f"not drawn: {absent}"
    if key == "container":
        wrong = [
            f"{name} is {_chain(ir, str(name))}, wanted {chain}"
            for name, chain in sorted(wanted.items())
            if _chain(ir, str(name)) != list(chain)
        ]
        return None if not wrong else "; ".join(wrong)
    if key == "drawn_times":
        wrong = [
            f"{name} is drawn {_count(ir, str(name))} times, wanted {times}"
            for name, times in sorted(wanted.items())
            if _count(ir, str(name)) != times
        ]
        return None if not wrong else "; ".join(wrong)
    return None


def _check_run(key: str, wanted: Any, runs: list[Run]) -> str | None:
    """Return a message when the run itself does not meet `key`, else None."""
    if key == "crash":
        crashed = sorted(run.name for run in runs if run.crashed)
        return None if bool(crashed) == bool(wanted) else f"crash is {bool(crashed)} ({crashed})"
    if key == "hang":
        hung = sorted(run.name for run in runs if run.hung)
        return None if bool(hung) == bool(wanted) else f"hang is {bool(hung)} ({hung})"
    if key == "exit":
        for run in runs:
            code = run.ir.exit_code if run.ir is not None else None
            if code is None:
                return f"{run.name} gave no exit code"
            if (wanted == "nonzero" and code == 0) or (wanted == "zero" and code != 0):
                return f"{run.name} exits {code}, wanted {wanted}"
            if isinstance(wanted, int) and code != wanted:
                return f"{run.name} exits {code}, wanted {wanted}"
        return None
    if key == "variants":
        return None if len(runs) == wanted else f"{len(runs)} templates, wanted {wanted}"
    if key == "identical_bytes":
        texts = [run.ir.to_json() for run in runs if run.ir is not None]
        if len(texts) != len(runs):
            return "a template gave no output"
        if wanted:
            return None if len(set(texts)) == 1 else "the outputs differ, wanted identical"
        if len(set(texts)) != len(texts):
            return "two templates gave the same output, wanted every pair to differ"
        return None
    if key == "not_checked":
        found = sorted({code for run in runs if run.ir is not None for code in run.ir.codes})
        return (
            None
            if found == sorted(map(str, wanted))
            else f"not_checked is {found}, wanted {wanted}"
        )
    return None


RUN_KEYS = frozenset({"crash", "hang", "exit", "variants", "identical_bytes", "not_checked"})


def run_fault(fault: dict[str, Any], evals: Path) -> list[str]:
    """Run one planted fault. Returns one message per way it failed; empty means it passed."""
    name = str(fault["id"])
    expect = fault["expect"]
    unknown = sorted(str(key) for key in expect if key not in KNOWN_KEYS)
    if unknown:
        return [f"{name}: unknown key {', '.join(unknown)} in expect"]
    target = evals / str(fault["input"])
    if not target.exists():
        return [f"{name}: the fixture {fault['input']} does not exist"]

    limits = Limits()
    if target.is_dir():
        limits, problem = _limits(target)
        if problem is not None:
            return [f"{name}: {problem}"]
        paths = sorted(p for p in target.iterdir() if p.is_file() and p.name != LIMITS_FILE)
        if not paths:
            return [f"{name}: the folder {fault['input']} holds no templates"]
    else:
        paths = [target]
    runs = [_execute(path, limits) for path in paths]

    failures: list[str] = []
    for key, wanted in expect.items():
        key = str(key)
        if key in RUN_KEYS:
            message = _check_run(key, wanted, runs)
            if message is not None:
                failures.append(f"{name}: {message}")
            continue
        for run in runs:
            if run.ir is None:
                failures.append(f"{name}: {run.name} gave no result, so {key} cannot be read")
                continue
            message = _check_ir(key, wanted, run.ir)
            if message is not None:
                where = f"{run.name}: " if len(runs) > 1 else ""
                failures.append(f"{name}: {where}{message}")
    return failures


def run_faults(
    faults: list[dict[str, Any]],
    evals: Path,
    on_result: Callable[[str, list[str]], None] | None = None,
) -> Report:
    """Run every fault. `run` counts those whose fixture exists, passed or not."""
    report = Report()
    for fault in faults:
        failures = run_fault(fault, evals)
        if on_result is not None:
            on_result(str(fault["id"]), failures)
        if (evals / str(fault["input"])).exists():
            report.run += 1
        if failures:
            report.failures.extend(failures)
        elif fault.get("side") == "must_catch":
            report.caught += 1
        else:
            report.allowed += 1
    return report
