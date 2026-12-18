"""The demo pictures come from recorded drawings of one development stack."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _export() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "export_demo", ROOT / "evals" / "baseline" / "export_demo.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["export_demo"] = module
    spec.loader.exec_module(module)
    return module


export = _export()
WRAP = "<mxfile><diagram><mxGraphModel><root>{}</root></mxGraphModel></diagram></mxfile>"


def test_the_demo_stack_is_not_a_held_out_stack() -> None:
    held_out = (ROOT / "evals" / "heldout.SHA256SUMS").read_text(encoding="utf-8")
    assert export.DEMO_STACK not in held_out


def test_every_recorded_drawing_the_pictures_come_from_exists() -> None:
    for contender in export.CONTENDERS:
        assert (
            ROOT / "evals" / "baseline" / "runs" / contender / f"{export.DEMO_STACK}.drawio"
        ).is_file()


def test_the_pictures_are_small_enough_to_commit_and_named_by_contender() -> None:
    images = ROOT / "docs" / "img"
    for contender in export.CONTENDERS:
        picture = images / f"demo-{contender}.png"
        assert picture.is_file(), f"{picture.name} is missing: run evals/baseline/export_demo.py"
        assert picture.stat().st_size < 500 * 1024


def test_a_drawing_with_a_link_or_script_is_not_exported(tmp_path: Path) -> None:
    bad = tmp_path / "bad.drawio"
    bad.write_text(WRAP.format('<mxCell link="https://x"/>'))
    with pytest.raises(ValueError, match="link"):
        export.refuse_active_content(bad)


def test_a_plain_drawing_passes_the_check(tmp_path: Path) -> None:
    ok = tmp_path / "ok.drawio"
    ok.write_text(WRAP.format('<mxCell value="a"/>'))
    export.refuse_active_content(ok)
