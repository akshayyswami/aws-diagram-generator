"""Reading a template: JSON and YAML, the CloudFormation tags, and the refusals.

Templates are untrusted input. Every refusal here has a code, never an exception.
"""

from __future__ import annotations

import pytest

from aws_diagram_generator.core.limits import DEFAULT_LIMITS, Limits
from aws_diagram_generator.core.loader import Refusal, load_document


def load(text: str, limits: Limits = DEFAULT_LIMITS) -> object:
    return load_document(text.encode("utf-8"), limits)


def refusal_code(text: str | bytes, limits: Limits = DEFAULT_LIMITS) -> str:
    data = text.encode("utf-8") if isinstance(text, str) else text
    result = load_document(data, limits)
    assert isinstance(result, Refusal), result
    return result.code


def test_default_limits_follow_cloudformation() -> None:
    assert DEFAULT_LIMITS.max_bytes == 1_048_576
    assert DEFAULT_LIMITS.max_resources == 500
    assert DEFAULT_LIMITS.max_depth == 64


def test_json_and_yaml_give_the_same_document() -> None:
    as_json = '{"Resources": {"Q": {"Type": "AWS::SQS::Queue", "Properties": {"Delay": 5}}}}'
    as_yaml = "Resources:\n  Q:\n    Type: AWS::SQS::Queue\n    Properties:\n      Delay: 5\n"
    assert load(as_json) == load(as_yaml)


def test_tab_indented_json_is_read_as_json() -> None:
    text = '{\n\t"Resources": {\n\t\t"Q": {"Type": "AWS::SQS::Queue"}\n\t}\n}\n'
    assert load(text) == {"Resources": {"Q": {"Type": "AWS::SQS::Queue"}}}


def test_short_tags_become_the_long_form() -> None:
    text = (
        "Resources:\n"
        "  A:\n"
        "    Properties:\n"
        "      R: !Ref B\n"
        "      G: !GetAtt B.Arn\n"
        "      S: !Sub '${B}-x'\n"
        "      Z: !GetAZs ''\n"
        "      P: !Select [0, !GetAZs '']\n"
        "      I: !ImportValue shared\n"
        "      C: !Condition IsProd\n"
        "      J: !Join ['-', [a, !Ref B]]\n"
        "      F: !If [IsProd, 1, !Ref 'AWS::NoValue']\n"
    )
    assert load(text) == {
        "Resources": {
            "A": {
                "Properties": {
                    "R": {"Ref": "B"},
                    "G": {"Fn::GetAtt": "B.Arn"},
                    "S": {"Fn::Sub": "${B}-x"},
                    "Z": {"Fn::GetAZs": ""},
                    "P": {"Fn::Select": [0, {"Fn::GetAZs": ""}]},
                    "I": {"Fn::ImportValue": "shared"},
                    "C": {"Condition": "IsProd"},
                    "J": {"Fn::Join": ["-", ["a", {"Ref": "B"}]]},
                    "F": {"Fn::If": ["IsProd", 1, {"Ref": "AWS::NoValue"}]},
                }
            }
        }
    }


def test_a_date_stays_a_string() -> None:
    assert load("AWSTemplateFormatVersion: 2010-09-09\nResources: {}\n") == {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Resources": {},
    }


def test_a_byte_order_mark_is_ignored() -> None:
    assert load_document(b'\xef\xbb\xbf{"Resources": {}}', DEFAULT_LIMITS) == {"Resources": {}}


@pytest.mark.parametrize(
    "text",
    [
        "Resources:\n  Q:\n    Type: !!python/object/apply:os.getcwd []\n",
        "Resources:\n  Q:\n    Type: !Unknown thing\n",
        "Resources:\n  Q: !!python/name:os.system\n",
    ],
)
def test_tags_outside_the_cloudformation_set_are_refused(text: str) -> None:
    assert refusal_code(text) == "unsafe-tag"


def test_an_alias_is_refused_before_it_can_expand() -> None:
    bomb = "a: &a [x, x, x, x, x, x, x, x, x]\n"
    previous = "a"
    for name in "bcdefghi":
        bomb += f"{name}: &{name} [{', '.join('*' + previous for _ in range(9))}]\n"
        previous = name
    assert refusal_code(bomb) == "alias"
    assert refusal_code("Resources: {}\nx: &y 1\nz: *y\n") == "alias"


def test_a_merge_key_is_refused() -> None:
    assert (
        refusal_code("base: {a: 1}\nResources:\n  Q:\n    <<: {Type: AWS::SQS::Queue}\n") == "alias"
    )


def test_a_repeated_key_is_refused_in_yaml_and_json() -> None:
    assert refusal_code("Resources:\n  Q: {Type: A}\n  Q: {Type: B}\n") == "duplicate-key"
    assert (
        refusal_code('{"Resources": {"Q": {"Type": "A"}, "Q": {"Type": "B"}}}') == "duplicate-key"
    )


def test_the_size_limit_is_checked_before_parsing() -> None:
    limits = Limits(max_bytes=100)
    assert refusal_code("# " + "x" * 200 + "\nResources: {}\n", limits) == "too-large"
    assert load("Resources: {}\n", limits) == {"Resources": {}}


def test_a_template_at_the_size_limit_is_read() -> None:
    text = "Resources: {}\n"
    assert load(text, Limits(max_bytes=len(text))) == {"Resources": {}}
    assert refusal_code(text, Limits(max_bytes=len(text) - 1)) == "too-large"


def test_the_depth_limit_applies_to_yaml_and_json() -> None:
    limits = Limits(max_depth=10)
    assert refusal_code("a: " + "[" * 12 + "]" * 12 + "\n", limits) == "too-deep"
    assert refusal_code('{"a": ' + "[" * 12 + "]" * 12 + "}", limits) == "too-deep"
    assert load("a: " + "[" * 5 + "]" * 5 + "\n", limits) == {"a": [[[[[]]]]]}


def test_a_scalar_counts_as_a_level_of_depth() -> None:
    # root mapping (1), key a's list (2), the number (3)
    assert load('{"a": [1]}', Limits(max_depth=3)) == {"a": [1]}
    assert refusal_code('{"a": [1]}', Limits(max_depth=2)) == "too-deep"


@pytest.mark.parametrize("kind", ["json", "yaml"])
def test_extreme_nesting_is_refused_not_a_crash(kind: str) -> None:
    deep = "[" * 100_000 + "]" * 100_000
    text = '{"a": ' + deep + "}" if kind == "json" else "a: " + deep + "\n"
    assert refusal_code(text, Limits(max_bytes=10_000_000)) == "too-deep"


@pytest.mark.parametrize(
    "data",
    [b"\xff\xfe\x00bad", b"Resources: [unclosed\n", b"a: 1\n---\nb: 2\n", b"{broken json"],
)
def test_text_that_is_not_a_template_is_a_parse_error(data: bytes) -> None:
    assert refusal_code(data) == "parse-error"


@pytest.mark.parametrize("text", ["- a\n- b\n", "just text\n", "42\n", "null\n", "[1, 2]", ""])
def test_a_document_that_is_not_a_mapping_is_not_a_template(text: str) -> None:
    assert refusal_code(text) == "not-a-template"


def test_json_that_is_invalid_but_valid_yaml_is_still_read() -> None:
    assert load("{Resources: {}}") == {"Resources": {}}


def test_a_refusal_names_where_and_why_without_echoing_the_input() -> None:
    result = load_document(b"Resources:\n  Q: !!python/name:os.system\n", DEFAULT_LIMITS)
    assert isinstance(result, Refusal)
    assert "line 2" in result.detail
    assert "os.system" not in result.detail


@pytest.mark.parametrize("kind", ["json", "yaml"])
def test_a_huge_integer_is_refused_not_a_crash(kind: str) -> None:
    digits = "9" * 5000
    text = '{"Resources": {}, "N": ' + digits + "}" if kind == "json" else "N: " + digits + "\n"
    assert refusal_code(text) == "parse-error"
