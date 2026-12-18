"""Read a template from bytes into a plain document, or refuse with a code.

JSON is read with the standard library. YAML is read with PyYAML's safe loader, narrowed to what
CloudFormation accepts: the short tags (`!Ref`, `!Sub` and the rest) become their long form
(`{"Ref": ...}`), dates stay strings, and anything else is refused. No tag can build a Python
object. Aliases, merge keys and repeated keys are refused too: CloudFormation does not accept
aliases or merge keys, an alias is the cheapest way to make a YAML reader run out of memory, and
a repeated key means the loader would pick which value the template "says".

Nothing here raises for bad input. A template that cannot be read gives a `Refusal`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import yaml

from aws_diagram_generator.core.limits import Limits

_MERGE_TAG = "tag:yaml.org,2002:merge"

# YAML tags that CloudFormation does not support, even though the safe loader does.
_UNSUPPORTED_TAGS = frozenset(
    f"tag:yaml.org,2002:{name}" for name in ("binary", "omap", "pairs", "set", "timestamp")
)

# Short tag -> key in the long form. `!Ref` and `!Condition` are the two without the `Fn::` prefix.
_SHORT_TAGS: dict[str, str] = {
    "!Ref": "Ref",
    "!Condition": "Condition",
    **{
        f"!{name}": f"Fn::{name}"
        for name in (
            "And",
            "Base64",
            "Cidr",
            "Equals",
            "FindInMap",
            "GetAZs",
            "GetAtt",
            "If",
            "ImportValue",
            "Join",
            "Length",
            "Not",
            "Or",
            "Select",
            "Split",
            "Sub",
            "ToJsonString",
            "Transform",
        )
    },
}


@dataclass(frozen=True)
class Refusal:
    """The template was not read. `code` is one of the "not checked" codes, `detail` says where."""

    code: str
    detail: str


class _Refused(Exception):  # noqa: N818 - carries a refusal out of the YAML loader
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(code)
        self.refusal = Refusal(code, detail)


def _line(mark: Any) -> str:
    return f"line {mark.line + 1}" if mark is not None else "unknown line"


def _refuse_unknown_tag(loader: yaml.SafeLoader, node: yaml.Node) -> Any:
    raise _Refused(
        "unsafe-tag", f"{_line(node.start_mark)}: a YAML tag that is not part of CloudFormation"
    )


def _short_tag(key: str) -> Callable[[yaml.SafeLoader, yaml.Node], dict[str, Any]]:
    def construct(loader: yaml.SafeLoader, node: yaml.Node) -> dict[str, Any]:
        value: Any
        if isinstance(node, yaml.ScalarNode):
            value = loader.construct_scalar(node)
        elif isinstance(node, yaml.SequenceNode):
            value = loader.construct_sequence(node, deep=True)
        elif isinstance(node, yaml.MappingNode):
            value = loader.construct_mapping(node, deep=True)
        else:  # pragma: no cover - PyYAML has only these three node kinds
            raise _Refused("parse-error", f"{_line(node.start_mark)}: unexpected node")
        return {key: value}

    return construct


class _Loader(yaml.SafeLoader):
    """SafeLoader with CloudFormation's tags, a depth cap, and no aliases or repeated keys."""

    def __init__(self, stream: str, max_depth: int) -> None:
        super().__init__(stream)
        self._max_depth = max_depth
        self._level = 0

    def _here(self) -> str:
        event = self.peek_event()  # type: ignore[no-untyped-call]
        return _line(event.start_mark)

    def compose_node(self, parent: yaml.Node | None, index: Any) -> yaml.Node | None:
        if self.check_event(yaml.AliasEvent):
            raise _Refused("alias", f"{self._here()}: YAML aliases are not accepted")
        self._level += 1
        try:
            if self._level > self._max_depth:
                raise _Refused("too-deep", f"{self._here()}: nested deeper than {self._max_depth}")
            return super().compose_node(parent, index)
        finally:
            self._level -= 1

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            where = _line(key_node.start_mark)
            if key_node.tag == _MERGE_TAG:
                raise _Refused("alias", f"{where}: merge keys are not accepted")
            key = self.construct_object(key_node, deep=True)
            if isinstance(key, (list, dict, set)):
                raise _Refused("parse-error", f"{where}: a key is not a plain value")
            if key in seen:
                raise _Refused("duplicate-key", f"{where}: a key is repeated")
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


# Class-level tables are copied here so the stock SafeLoader is left alone.
_Loader.yaml_constructors = {
    **{
        tag: constructor
        for tag, constructor in yaml.SafeLoader.yaml_constructors.items()
        if tag not in _UNSUPPORTED_TAGS
    },
    **{tag: _short_tag(key) for tag, key in _SHORT_TAGS.items()},
    None: _refuse_unknown_tag,
}
_Loader.yaml_implicit_resolvers = {
    first: [(tag, pattern) for tag, pattern in rules if tag not in _UNSUPPORTED_TAGS]
    for first, rules in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _json_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _Refused("duplicate-key", "a JSON object repeats a key")
        result[key] = value
    return result


def _depth(root: Any) -> int:
    """Levels of nesting, counting a scalar as a level. Iterative, so it cannot overflow."""
    deepest = 0
    stack: list[tuple[Any, int]] = [(root, 1)]
    while stack:
        node, level = stack.pop()
        deepest = max(deepest, level)
        if isinstance(node, dict):
            stack.extend((child, level + 1) for child in node.values())
        elif isinstance(node, list):
            stack.extend((child, level + 1) for child in node)
    return deepest


def _load_json(text: str, limits: Limits) -> Any:
    document = json.loads(text, object_pairs_hook=_json_pairs)
    if _depth(document) > limits.max_depth:
        raise _Refused("too-deep", f"nested deeper than {limits.max_depth}")
    return document


def _load_yaml(text: str, limits: Limits) -> Any:
    loader = _Loader(text, limits.max_depth)
    try:
        return loader.get_single_data()
    finally:
        loader.dispose()


def load_document(data: bytes, limits: Limits) -> dict[str, Any] | Refusal:
    """Return the template as a dict, or the reason it was not read."""
    if len(data) > limits.max_bytes:
        return Refusal("too-large", f"{len(data)} bytes, the limit is {limits.max_bytes}")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return Refusal("parse-error", "the file is not valid UTF-8")

    try:
        document: Any = None
        read = False
        if text.lstrip().startswith("{"):
            try:
                document = _load_json(text, limits)
                read = True
            except json.JSONDecodeError:
                pass  # a YAML flow mapping, or broken JSON: the YAML reader decides
        if not read:
            document = _load_yaml(text, limits)
    except _Refused as refused:
        return refused.refusal
    except RecursionError:
        return Refusal("too-deep", "nested too deeply to read")
    except ValueError:
        # Python refuses an integer of more than 4,300 digits. No template holds one.
        return Refusal("parse-error", "a number in the file is too long to read")
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        problem = getattr(exc, "problem", None) or "invalid YAML"
        return Refusal("parse-error", f"{_line(mark)}: {problem}")

    if not isinstance(document, dict):
        return Refusal("not-a-template", "the top level of the file is not a mapping")
    return document
