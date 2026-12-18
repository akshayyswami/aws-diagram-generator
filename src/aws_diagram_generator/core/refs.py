"""Find what a resource refers to: `Ref`, `Fn::GetAtt`, `Fn::Sub` and `Fn::ImportValue`.

Only `Properties` and `Metadata` are read. `DependsOn`, `Condition` and the policy keys say how
CloudFormation orders or guards a resource, not what it uses, so they give no reference here.
Both branches of an `Fn::If` are read: the tool never evaluates a condition.

The walk is iterative, so a deep template cannot overflow the stack.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any

Path = tuple[str | int, ...]

_SECTIONS = ("Properties", "Metadata")


@dataclass(frozen=True)
class Reference:
    """A use of another resource of the template. `path` is where it sits in the resource body."""

    target: str
    kind: str  # "ref", "getatt" or "sub"
    path: Path


@dataclass(frozen=True)
class Scan:
    """Everything one resource refers to, in a fixed order."""

    references: tuple[Reference, ...]
    imports: tuple[str, ...]  # export names from Fn::ImportValue
    unresolved: tuple[str, ...]  # names that are not a resource, parameter or pseudo parameter
    transforms: int  # how many Fn::Transform the resource holds


def _path_key(path: Path) -> tuple[str, ...]:
    return tuple(str(part) for part in path)


def _variables(text: str) -> list[str]:
    """What sits between each `${` and the next `}`, read in one pass.

    A regular expression for this rescans to the end of the text for every `${` that is never
    closed, which takes minutes on a megabyte of `${`. Here a missing `}` ends the search, since
    no later `${` can be closed either.
    """
    found: list[str] = []
    position = 0
    while True:
        start = text.find("${", position)
        if start < 0:
            return found
        end = text.find("}", start + 2)
        if end < 0:
            return found
        found.append(text[start + 2 : end])
        position = end + 1


def _sub_names(text: str) -> list[str]:
    names: list[str] = []
    for variable in _variables(text):
        content = variable.strip()
        if not content or content.startswith("!"):  # ${!Literal} is the escape
            continue
        names.append(content.split(".", 1)[0])
    return names


def _getatt_name(value: Any) -> str | None:
    if isinstance(value, str):
        return value.split(".", 1)[0] or None
    if isinstance(value, list) and value and isinstance(value[0], str):
        return value[0]
    return None


def _export_name(argument: Any) -> str:
    if isinstance(argument, str):
        return argument
    if isinstance(argument, dict) and len(argument) == 1 and "Fn::Sub" in argument:
        built = argument["Fn::Sub"]
        if isinstance(built, str):
            return built
        if isinstance(built, list) and built and isinstance(built[0], str):
            return built[0]
    return "<expression>"


def scan_resource(
    body: Mapping[str, Any], resource_ids: Collection[str], parameter_names: Collection[str]
) -> Scan:
    """Read one resource body. `resource_ids` and `parameter_names` say what a name can be."""
    found: dict[tuple[str, str, tuple[str, ...]], Reference] = {}
    imports: set[str] = set()
    unresolved: set[str] = set()
    transforms = 0

    def classify(name: str, kind: str, path: Path, local: frozenset[str]) -> None:
        if name in local:
            return
        if name in resource_ids:
            found.setdefault((name, kind, _path_key(path)), Reference(name, kind, path))
        elif not name.startswith("AWS::") and name not in parameter_names:
            unresolved.add(name)

    stack: list[tuple[Path, Any]] = [
        ((section,), body[section]) for section in _SECTIONS if section in body
    ]
    while stack:
        path, node = stack.pop()
        if isinstance(node, dict):
            if len(node) == 1:
                ((key, value),) = node.items()
                if key == "Ref" and isinstance(value, str):
                    classify(value, "ref", path, frozenset())
                    continue
                if key == "Fn::GetAtt":
                    name = _getatt_name(value)
                    if name is not None:
                        classify(name, "getatt", path, frozenset())
                        continue
                if key == "Fn::Sub":
                    text: Any = value
                    local: frozenset[str] = frozenset()
                    if isinstance(value, list) and value and isinstance(value[0], str):
                        text = value[0]
                        variables = value[1] if len(value) > 1 else None
                        if isinstance(variables, dict):
                            local = frozenset(str(name) for name in variables)
                            stack.extend(
                                ((*path, "Fn::Sub", 1, str(name)), item)
                                for name, item in variables.items()
                            )
                    if isinstance(text, str):
                        for name in _sub_names(text):
                            classify(name, "sub", path, local)
                        continue
                if key == "Fn::ImportValue":
                    imports.add(_export_name(value))
                    if isinstance(value, (dict, list)):
                        stack.append(((*path, "Fn::ImportValue"), value))
                    continue
                if key == "Fn::Transform":
                    transforms += 1
                    continue
            stack.extend(((*path, str(name)), item) for name, item in node.items())
        elif isinstance(node, list):
            stack.extend(((*path, index), item) for index, item in enumerate(node))

    references = tuple(
        sorted(found.values(), key=lambda ref: (_path_key(ref.path), ref.target, ref.kind))
    )
    return Scan(references, tuple(sorted(imports)), tuple(sorted(unresolved)), transforms)
