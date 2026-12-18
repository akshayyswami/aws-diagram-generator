"""The rule that picks the layout engine from the bake-off numbers."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "evals") not in sys.path:
    sys.path.insert(0, str(ROOT / "evals"))

from harness import winner  # noqa: E402


def row(overlaps: int = 0, crossings: int = 0, area: int = 100, **more: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "overlaps": overlaps,
        "crossings": crossings,
        "area": area,
        "problems": 0,
        "unfaithful": 0,
        "cramped_titles": 0,
        "identical_bytes": True,
    }
    return {**base, **more}


def test_the_lowest_overlaps_plus_crossings_wins() -> None:
    table = {"grid": row(0, 53), "dot-tb": row(0, 8), "elk-right": row(0, 9)}
    assert winner.choose(table) == "dot-tb"


def test_overlaps_count_as_much_as_crossings() -> None:
    table = {"dot-tb": row(overlaps=5, crossings=0), "dot-lr": row(overlaps=0, crossings=4)}
    assert winner.choose(table) == "dot-lr"


def test_a_tie_goes_to_the_one_with_fewer_system_dependencies() -> None:
    table = {"elk-down": row(0, 8), "dot-tb": row(0, 8), "grid": row(0, 8)}
    assert winner.choose(table) == "grid"
    del table["grid"]
    assert winner.choose(table) == "dot-tb"


def test_the_same_dependencies_and_the_same_total_goes_to_the_smaller_page() -> None:
    table = {"dot-lr": row(0, 8, area=6_000_000), "dot-tb": row(0, 8, area=5_000_000)}
    assert winner.choose(table) == "dot-tb"


def test_a_full_tie_is_settled_by_name_so_the_choice_never_flips() -> None:
    table = {"dot-lr": row(0, 8), "dot-tb": row(0, 8)}
    assert winner.choose(table) == "dot-lr"


@pytest.mark.parametrize(
    "bad",
    [
        {"problems": 1},
        {"unfaithful": 2},
        {"cramped_titles": 4},
        {"identical_bytes": False},
    ],
)
def test_a_contender_with_a_broken_file_or_unstable_bytes_cannot_win(
    bad: dict[str, Any],
) -> None:
    table = {"dot-tb": row(0, 1, **bad), "grid": row(0, 50)}
    assert winner.choose(table) == "grid"


def test_a_contender_that_could_not_run_is_left_out() -> None:
    table: dict[str, dict[str, Any]] = {
        "elk-down": {"unavailable": "node not found"},
        "grid": row(0, 50),
    }
    assert winner.choose(table) == "grid"


def test_nobody_eligible_is_an_error_not_a_guess() -> None:
    with pytest.raises(ValueError, match="no contender"):
        winner.choose({"grid": row(0, 5, problems=1)})
    with pytest.raises(ValueError, match="no contender"):
        winner.choose({})


def test_dependencies_are_counted_by_the_engine_name() -> None:
    assert winner.dependencies("grid") == 0
    assert winner.dependencies("dot-lr") == 1
    assert winner.dependencies("elk-right") == 2
    with pytest.raises(ValueError, match="unknown"):
        winner.dependencies("magic")
