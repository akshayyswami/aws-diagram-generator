"""Pick the layout engine from the bake-off numbers.

The rule is the one in docs/SPEC.md and docs/DECISIONS.md, written down once:

1. A contender is eligible only if its files had no structural problem, every box matched the IR,
   no frame title was cut off and the bytes were identical across runs and hash seeds. A contender
   that could not run (its tool is missing) is left out, never scored as zero.
2. The lowest overlaps plus crossings wins.
3. A tie goes to fewer system dependencies, then to the smaller page, then to the name, so the
   choice never flips between runs.
"""

from __future__ import annotations

from typing import Any

_DEPENDENCIES = {"grid": 0, "dot": 1, "elk": 2}  # none; Graphviz; Node and the elkjs package


def dependencies(name: str) -> int:
    engine = name.split("-", 1)[0]
    if engine not in _DEPENDENCIES:
        raise ValueError(f"unknown engine {name!r}")
    return _DEPENDENCIES[engine]


def _eligible(row: dict[str, Any]) -> bool:
    return (
        "unavailable" not in row
        and row.get("problems") == 0
        and row.get("unfaithful") == 0
        and row.get("cramped_titles") == 0
        and row.get("identical_bytes") is True
    )


def choose(table: dict[str, dict[str, Any]]) -> str:
    ranked = sorted(
        (
            (row["overlaps"] + row["crossings"], dependencies(name), row["area"], name)
            for name, row in table.items()
            if _eligible(row)
        )
    )
    if not ranked:
        raise ValueError("no contender is eligible")
    return ranked[0][3]
