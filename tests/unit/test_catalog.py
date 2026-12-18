"""The catalogue in the code must say what docs/labelling.md says.

The labels in evals/labels/ are written from that page. If the tables in the code drift from it,
the number would measure two different rules.
"""

from __future__ import annotations

import re
from pathlib import Path

from aws_diagram_generator.core import catalog

DOC = Path(__file__).resolve().parents[2] / "docs" / "labelling.md"
TICKS = re.compile(r"`([^`]+)`")


def section(heading: str) -> list[list[str]]:
    """Rows of the first table after `heading`, as lists of cells."""
    lines = DOC.read_text(encoding="utf-8").splitlines()
    start = lines.index(heading)
    rows: list[list[str]] = []
    for line in lines[start + 1 :]:
        if line.startswith("#") and rows:
            break
        if line.startswith("|") and not set(line) <= set("|- "):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows[1:]  # the header row


def ticks(cell: str) -> list[str]:
    return TICKS.findall(cell)


def test_the_folded_table_matches_the_code() -> None:
    types: dict[str, str] = {}
    prefixes: dict[str, str] = {}
    for first, reason in section("## What is folded"):
        name = ticks(first)[0]
        (prefixes if name.endswith("::") else types)[name] = reason
    assert types == catalog.FOLDED_TYPES
    assert prefixes == dict(catalog.FOLDED_PREFIXES)


def test_the_subnet_table_matches_the_code() -> None:
    rows = {
        ticks(first)[0]: set(ticks(properties)) for first, properties in section("### By subnet")
    }
    in_code = {
        type_name: {catalog.format_pattern(pattern) for pattern in patterns}
        for type_name, patterns in catalog.SUBNET_CARRIERS.items()
    }
    assert rows == in_code


def test_the_subnet_group_table_matches_the_code() -> None:
    rows = {
        ticks(first)[0]: (ticks(prop)[0], ticks(group)[0])
        for first, prop, group in section("### By subnet group")
    }
    in_code = {
        type_name: (carrier.property, carrier.group_type)
        for type_name, carrier in catalog.GROUP_CARRIERS.items()
    }
    assert rows == in_code


def test_the_vpc_only_table_matches_the_code() -> None:
    rows = {ticks(first)[0]: ticks(prop)[0] for first, prop in section("### By VPC only")}
    assert rows == catalog.VPC_CARRIERS


def test_about_forty_five_types_get_a_shape() -> None:
    assert 40 <= len(catalog.KNOWN_TYPES) <= 50


def test_a_type_is_never_both_known_and_folded() -> None:
    overlap = set(catalog.KNOWN_TYPES) & set(catalog.FOLDED_TYPES)
    assert overlap == set()
    assert not any(name.startswith("AWS::IAM::") for name in catalog.KNOWN_TYPES)


def test_the_frames_are_known_types() -> None:
    assert set(catalog.FRAME_TYPES) <= set(catalog.KNOWN_TYPES)


def test_classify_gives_one_kind_per_type() -> None:
    assert catalog.classify("AWS::Lambda::Function") == ("drawn", None)
    assert catalog.classify("AWS::IAM::ManagedPolicy") == ("folded", "IAM plumbing")
    assert catalog.classify("AWS::Lambda::Permission") == ("folded", "Lambda permission")
    assert catalog.classify("AWS::Foo::Bar") == ("generic", None)
    assert catalog.classify("Custom::Thing") == ("generic", None)


def test_every_connector_is_a_folded_type() -> None:
    assert set(catalog.CONNECTORS) <= set(catalog.FOLDED_TYPES)


def test_every_group_carrier_names_a_folded_group_type() -> None:
    for carrier in catalog.GROUP_CARRIERS.values():
        assert carrier.group_type in catalog.FOLDED_TYPES


def test_a_path_pattern_matches_list_positions_only_where_it_says() -> None:
    pattern = ("Properties", "NetworkInterfaces", "*", "SubnetId")
    assert catalog.pattern_matches(pattern, ("Properties", "NetworkInterfaces", 0, "SubnetId"))
    assert not catalog.pattern_matches(
        pattern, ("Properties", "NetworkInterfaces", "x", "SubnetId")
    )
    assert catalog.pattern_matches(("Properties", "VpcId"), ("Properties", "VpcId"))
    assert not catalog.pattern_matches(("Properties", "VpcId"), ("Properties", "Other"))
    assert catalog.format_pattern(pattern) == "NetworkInterfaces[].SubnetId"
