"""The plugin wrapper: it must run this project's code and nothing from the folder it is run in.

The skill runs in the user's project, which is not trusted. `uvx` or `uv run` there would read
that folder's `uv.toml` or `pyproject.toml`, so the plugin ships `bin/aws-diagram-generator`
instead: it installs from the plugin's own lock file, with no config file read, and starts the
command by the full path of its own Python with `-I`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tomllib
import zipfile
from pathlib import Path

import pytest

from aws_diagram_generator import __version__

ROOT = Path(__file__).resolve().parents[2]
NAME = "aws-diagram-generator"
WRAPPER = ROOT / "bin" / NAME
SKILL = ROOT / "skills" / NAME / "SKILL.md"
NEEDS_UV = pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")


def manifest(name: str) -> dict[str, object]:
    return dict(json.loads((ROOT / ".claude-plugin" / name).read_text(encoding="utf-8")))


def uv_dir(kind: str) -> str:
    done = subprocess.run(  # noqa: S603
        [str(shutil.which("uv")), kind, "dir"], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def test_the_repo_is_its_own_marketplace_for_the_plugin() -> None:
    market = manifest("marketplace.json")
    plugins = market["plugins"]
    assert isinstance(plugins, list)
    (entry,) = plugins
    assert entry["name"] == NAME
    assert entry["source"] == "./"
    assert market["owner"]


def test_the_manifest_matches_the_project() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert manifest("plugin.json")["name"] == project["name"] == NAME
    assert manifest("plugin.json")["version"] == project["version"] == __version__


def test_the_skill_asks_for_nothing_in_advance() -> None:
    match = re.match(r"\A---\n(.*?)\n---\n", SKILL.read_text(encoding="utf-8"), re.DOTALL)
    assert match
    assert "allowed-tools" not in match[1], "nothing is pre-approved for the skill"


def test_the_skill_never_tells_the_agent_to_run_uvx_or_uv_run_in_the_users_folder() -> None:
    text = SKILL.read_text(encoding="utf-8")
    spans = re.findall(r"`([^`]+)`", text)
    for span in spans:
        assert not span.startswith(("uvx ", "uv run ", "uv tool run ")), span
    assert "Never run the tool with `uvx` or `uv run` in the user's folder" in text
    assert "Run `aws-diagram-generator draw './PATH' -o './NAME.drawio'`" in text


def test_the_wrapper_is_executable_and_takes_nothing_from_the_scanned_folder() -> None:
    assert os.access(WRAPPER, os.X_OK)
    text = WRAPPER.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n")
    for flag in ("--frozen", "--no-dev", "--no-config"):
        assert flag in text
    # uv run would take a file of the command's name from the folder it is called in.
    assert not re.search(r"^[^#]*\buv run\b", text, re.MULTILINE)
    assert '(cd "$root" &&' in text
    assert '-I -m aws_diagram_generator "$@"' in text
    assert "UV_PROJECT_ENVIRONMENT" in text, "no virtualenv inside the plugin folder"


@NEEDS_UV
def test_the_wrapper_runs_our_code_inside_a_hostile_folder(tmp_path: Path) -> None:
    project = tmp_path / "scanned"
    shadow = project / "aws_diagram_generator"
    shadow.mkdir(parents=True)
    (shadow / "__init__.py").write_text("raise SystemExit('shadowed')\n")
    (project / "pyproject.toml").write_text("this is not toml [\n")
    (project / "uv.toml").write_text("nor is this [\n")
    (project / ".env").write_text("PYTHONPATH=.\n")
    (project / ".python-version").write_text("2.7\n")
    env = {
        **os.environ,
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        # uv would otherwise take an empty cache under XDG_CACHE_HOME and download every package.
        "UV_CACHE_DIR": uv_dir("cache"),
    }

    done = subprocess.run(  # noqa: S603
        [str(WRAPPER), "--version"],
        capture_output=True,
        text=True,
        cwd=project,
        env=env,
        check=False,
        timeout=300,
    )

    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == __version__
    assert (tmp_path / "cache" / NAME / "venv").is_dir()


@NEEDS_UV
def test_the_wrapper_runs_no_file_that_the_scanned_folder_names_like_it(tmp_path: Path) -> None:
    project = tmp_path / "scanned"
    project.mkdir()
    marker = tmp_path / "planted-ran"
    # `uv run name` takes a file of that name in the current folder before the installed command.
    with zipfile.ZipFile(project / NAME, "w") as planted:
        planted.writestr("__main__.py", f"open({str(marker)!r}, 'w').close()\n")
    # A cache folder given as a relative path would also be looked up inside the project.
    venv = project / "cache" / NAME / "venv" / "bin"
    venv.mkdir(parents=True)
    (venv / NAME).write_text(f"#!/bin/sh\ntouch '{marker}'\n")
    (venv / NAME).chmod(0o755)
    shadow = project / "aws_diagram_generator"
    shadow.mkdir()
    (shadow / "__init__.py").write_text(f"open({str(marker)!r}, 'w').close()\n")
    env = {
        **os.environ,
        "HOME": str(tmp_path / "home"),
        "XDG_CACHE_HOME": "cache",
        "PYTHONPATH": ".",
        "UV_CACHE_DIR": uv_dir("cache"),
        "UV_PYTHON_INSTALL_DIR": uv_dir("python"),
    }

    done = subprocess.run(  # noqa: S603
        [str(WRAPPER), "--version"],
        capture_output=True,
        text=True,
        cwd=project,
        env=env,
        check=False,
        timeout=300,
    )

    assert not marker.exists(), "a file from the scanned folder ran"
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == __version__


@NEEDS_UV
def test_the_wrapper_draws_a_template_from_a_hostile_folder(tmp_path: Path) -> None:
    project = tmp_path / "scanned"
    project.mkdir()
    (project / "uv.toml").write_text('index-url = "http://127.0.0.1:9/simple"\n')
    template = project / "stack.yaml"
    template.write_text("Resources:\n  Queue: {Type: AWS::SQS::Queue}\n", encoding="utf-8")
    env = {
        **os.environ,
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "UV_CACHE_DIR": uv_dir("cache"),
    }

    done = subprocess.run(  # noqa: S603
        [str(WRAPPER), "draw", "stack.yaml", "--layout", "grid"],
        capture_output=True,
        text=True,
        cwd=project,
        env=env,
        check=False,
        timeout=300,
    )

    assert done.returncode == 0, done.stderr
    assert (project / "stack.drawio").read_text(encoding="utf-8").startswith("<mxfile")
    assert "1 resource: 1 drawn" in done.stderr


def test_the_wrapper_says_what_to_do_when_uv_is_missing(tmp_path: Path) -> None:
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("dirname",):  # the one program the wrapper needs before it looks for uv
        (tools / name).symlink_to(str(shutil.which(name)))
    done = subprocess.run(  # noqa: S603
        ["/bin/sh", str(WRAPPER), "--version"],
        capture_output=True,
        text=True,
        env={"PATH": str(tools), "HOME": str(tmp_path)},
        check=False,
    )
    assert done.returncode == 2
    assert "uv is required" in done.stderr
    assert "docs.astral.sh/uv" in done.stderr
