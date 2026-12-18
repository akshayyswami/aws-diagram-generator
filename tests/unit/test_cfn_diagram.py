"""How cfn-diagram is run: pinned, local files only, no AWS, no network, writes in one folder."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evals"))

from harness import cfn_diagram  # noqa: E402


def test_the_command_draws_one_local_template_in_ci_mode_with_absolute_paths() -> None:
    words = cfn_diagram.command("node", "/i/index.js", Path("/s/a.yaml"), Path("/o/a.drawio"))
    assert words[:3] == ["node", "/i/index.js", "draw.io"]
    assert "-c" in words
    assert words[words.index("-t") + 1] == "/s/a.yaml"
    assert words[words.index("-o") + 1] == "/o/a.drawio"


def test_the_command_never_asks_for_aws_or_a_cdk_synth() -> None:
    words = " ".join(cfn_diagram.command("node", "/i/index.js", Path("/s/a.yaml"), Path("/o/a")))
    for forbidden in (
        "--stacks",
        "-s ",
        "--skip-synth",
        "browse",
        "--profile",
        "--region",
        "synth",
    ):
        assert forbidden not in words


def test_the_environment_holds_only_the_path_and_an_empty_home() -> None:
    env = cfn_diagram.environment("/bin:/usr/bin", "/empty-home")
    assert env == {"PATH": "/bin:/usr/bin", "HOME": "/empty-home"}


def test_the_sandbox_denies_the_network_and_writes_outside_two_folders() -> None:
    text = cfn_diagram.sandbox_profile(Path("/o"), Path("/h"))
    assert "(deny network*)" in text
    assert '(subpath "/o")' in text
    assert '(subpath "/h")' in text
    assert "(deny file-write*" in text


def test_a_path_with_a_quote_cannot_break_out_of_the_profile() -> None:
    text = cfn_diagram.sandbox_profile(Path('/o"))(allow network*'), Path("/h"))
    assert "(allow network*" not in text.replace('\\"))(allow network*', "")
    assert '\\"' in text


def test_the_wrapped_command_goes_through_sandbox_exec_when_there_is_a_profile() -> None:
    inner = ["node", "x"]
    assert cfn_diagram.wrap(inner, Path("/p.sb")) == ["sandbox-exec", "-f", "/p.sb", "node", "x"]
    assert cfn_diagram.wrap(inner, None) == inner


def test_the_pinned_package_and_version_are_what_the_record_names() -> None:
    assert cfn_diagram.PACKAGE == "@mhlabs/cfn-diagram"
    assert cfn_diagram.VERSION == "1.1.40"
