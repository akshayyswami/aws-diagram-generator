"""Where each resource sits: the chain of frames around it, outermost first.

The rule, from docs/labelling.md: a resource sits in the lowest frame that holds all of its
subnets. One subnet gives that subnet, subnets in two zones give the VPC, and a resource with no
VPC setting sits outside every frame. Only the types in the tables of `catalog` are placed.

When the template does not say, the tool says so. A subnet list that is a parameter, an import or
a literal, a VPC that is not in the template, an `Fn::If` in the subnet property: the resource is
drawn outside every frame and listed as not checked. It never picks a frame.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from aws_diagram_generator.core import catalog
from aws_diagram_generator.core.model import Frame, NotChecked

Chain = tuple[str, ...]

_VPC = "AWS::EC2::VPC"
_SUBNET = "AWS::EC2::Subnet"


@dataclass(frozen=True)
class Placement:
    containers: dict[str, Chain]  # logical ID -> chain, for every resource that is not folded
    frames: tuple[Frame, ...]
    notes: tuple[NotChecked, ...]


def _properties(body: Mapping[str, Any]) -> Mapping[str, Any]:
    properties = body.get("Properties")
    return properties if isinstance(properties, dict) else {}


def _ref_name(value: Any) -> str | None:
    if isinstance(value, dict) and len(value) == 1 and isinstance(value.get("Ref"), str):
        return str(value["Ref"])
    return None


def _is_absent(value: Any) -> bool:
    """A property that is not there, is null, is `AWS::NoValue` or is an empty list."""
    return value is None or value == [] or _ref_name(value) == "AWS::NoValue"


def _contains_if(value: Any) -> bool:
    stack = [value]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if "Fn::If" in node:
                return True
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return False


def _values_at(body: Mapping[str, Any], pattern: catalog.Pattern) -> list[Any]:
    nodes: list[Any] = [body]
    for step in pattern:
        following: list[Any] = []
        for node in nodes:
            if step == "*":
                if isinstance(node, list):
                    following.extend(node)
            elif isinstance(node, dict) and step in node:
                following.append(node[step])
        nodes = following
    return nodes


_MAX_INDEX_DIGITS = 9


def _index(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    # isdigit() is true for a superscript two, which int() rejects, and int() stops at 4300 digits.
    if (
        isinstance(value, str)
        and value.isascii()
        and value.isdecimal()
        and len(value) <= _MAX_INDEX_DIGITS
    ):
        return int(value)
    return None


def _zones_of_this_region(source: Any) -> bool:
    """`Fn::GetAZs` with an empty string or the region of the stack."""
    if not (isinstance(source, dict) and len(source) == 1 and "Fn::GetAZs" in source):
        return False
    argument = source["Fn::GetAZs"]
    return argument == "" or _ref_name(argument) == "AWS::Region"


def _zone_name(value: Any) -> str | None:
    """`us-east-1a` as written, or `Az<n>` for Select n over the zones of this region."""
    if isinstance(value, str) and value:
        return value
    if isinstance(value, dict) and len(value) == 1 and "Fn::Select" in value:
        arguments = value["Fn::Select"]
        if isinstance(arguments, list) and len(arguments) == 2:
            index = _index(arguments[0])
            if index is not None and _zones_of_this_region(arguments[1]):
                return f"Az{index}"
    return None


def _common_prefix(chains: list[Chain]) -> Chain:
    first = chains[0]
    length = 0
    while length < len(first) and all(
        len(chain) > length and chain[length] == first[length] for chain in chains
    ):
        length += 1
    return first[:length]


def _from_subnets(
    resource: str, nodes: list[Any], subnet_chains: Mapping[str, Chain]
) -> tuple[Chain, NotChecked | None]:
    if any(_contains_if(node) for node in nodes):
        return (), NotChecked(
            "conditional-placement", resource, "an Fn::If in the subnet property is not evaluated"
        )
    items: list[Any] = []
    for node in nodes:
        items.extend(node if isinstance(node, list) else [node])
    chains: list[Chain] = []
    for item in items:
        name = _ref_name(item)
        if name is None or name not in subnet_chains:
            return (), NotChecked(
                "subnet-unresolved", resource, "a subnet is not a Ref to a subnet of this template"
            )
        chains.append(subnet_chains[name])
    return (_common_prefix(chains), None) if chains else ((), None)


def _place(
    resource: str,
    body: Mapping[str, Any],
    bodies: Mapping[str, Mapping[str, Any]],
    vpcs: frozenset[str],
    subnet_chains: Mapping[str, Chain],
) -> tuple[Chain, NotChecked | None]:
    type_name = str(body["Type"])
    properties = _properties(body)

    patterns = catalog.SUBNET_CARRIERS.get(type_name, ())
    present = [
        node for pattern in patterns for node in _values_at(body, pattern) if not _is_absent(node)
    ]
    if present:
        return _from_subnets(resource, present, subnet_chains)

    carrier = catalog.GROUP_CARRIERS.get(type_name)
    if carrier is not None and not _is_absent(properties.get(carrier.property)):
        group = _ref_name(properties[carrier.property])
        group_body = bodies.get(group) if group is not None else None
        if group_body is None or group_body.get("Type") != carrier.group_type:
            return (), NotChecked(
                "subnet-unresolved",
                resource,
                "the subnet group is not a Ref to a group of this template",
            )
        subnets = [
            node
            for node in _values_at(group_body, catalog.GROUP_SUBNETS[carrier.group_type])
            if not _is_absent(node)
        ]
        if not subnets:
            return (), NotChecked("subnet-unresolved", resource, "the subnet group has no subnets")
        return _from_subnets(resource, subnets, subnet_chains)

    vpc_property = catalog.VPC_CARRIERS.get(type_name)
    if vpc_property is not None and not _is_absent(properties.get(vpc_property)):
        vpc = _ref_name(properties[vpc_property])
        if vpc is not None and vpc in vpcs:
            return (vpc,), None
        return (), NotChecked(
            "vpc-unresolved", resource, "the VPC is not a Ref to a VPC of this template"
        )
    return (), None


_KIND_WORDS = {"az": "an availability zone", "subnet": "a subnet", "vpc": "a VPC"}


def _clashes(frames: set[Frame]) -> list[NotChecked]:
    """One note for each place that holds two frames of different kinds with the same name.

    A chain is a list of names, so a subnet and an availability zone of one VPC that share a name
    could not be told apart: the subnet's resources would be drawn in the zone or the other way
    round. The template is refused. The detail names no template text, because the refusal is
    printed for a reader that may be an agent.
    """
    kinds: dict[tuple[Chain, str], set[str]] = {}
    for frame in frames:
        kinds.setdefault((frame.parent, frame.name), set()).add(frame.kind)
    return [
        NotChecked(
            "frame-name-clash",
            None,
            " and ".join(_KIND_WORDS.get(kind, f"a {kind}") for kind in sorted(found))
            + " in one place share a name, so a chain of frame names cannot tell them apart",
        )
        for found in (kinds[key] for key in sorted(kinds))
        if len(found) > 1
    ]


def place(bodies: Mapping[str, Mapping[str, Any]]) -> Placement:
    """Work out the chain of every resource that is not folded. Each body has a `Type`."""
    vpcs = frozenset(name for name, body in bodies.items() if body["Type"] == _VPC)
    containers: dict[str, Chain] = {}
    subnet_chains: dict[str, Chain] = {}
    frames: set[Frame] = set()
    notes: list[NotChecked] = []

    for name in sorted(vpcs):
        containers[name] = ()
        frames.add(Frame("vpc", name, ()))

    for name, body in sorted(bodies.items()):
        if body["Type"] != _SUBNET:
            continue
        properties = _properties(body)
        vpc = _ref_name(properties.get("VpcId"))
        parent: Chain = ()
        if vpc is not None and vpc in vpcs:
            zone = _zone_name(properties.get("AvailabilityZone"))
            if zone is None:
                notes.append(
                    NotChecked(
                        "az-unresolved", name, "the zone is not a name or a Select of GetAZs"
                    )
                )
                parent = (vpc,)
            else:
                frames.add(Frame("az", zone, (vpc,)))
                parent = (vpc, zone)
        else:
            notes.append(
                NotChecked("vpc-unresolved", name, "the VPC is not a Ref to a VPC of this template")
            )
        containers[name] = parent
        subnet_chains[name] = (*parent, name)
        frames.add(Frame("subnet", name, parent))

    for name, body in sorted(bodies.items()):
        type_name = str(body["Type"])
        if type_name in catalog.FRAME_TYPES or catalog.classify(type_name)[0] == "folded":
            continue
        chain, note = _place(name, body, bodies, vpcs, subnet_chains)
        containers[name] = chain
        if note is not None:
            notes.append(note)

    notes.extend(_clashes(frames))
    ordered = tuple(sorted(frames, key=lambda frame: (frame.parent, frame.kind, frame.name)))
    return Placement(containers, ordered, tuple(notes))
