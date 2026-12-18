"""Finding what a resource refers to: Ref, GetAtt, Sub, ImportValue."""

from __future__ import annotations

from typing import Any

from aws_diagram_generator.core.refs import Scan, scan_resource

IDS = frozenset({"Bucket", "Queue", "Fn"})
PARAMS = frozenset({"Env"})


def scan(properties: dict[str, Any], **extra: Any) -> Scan:
    return scan_resource({"Type": "AWS::X::Y", "Properties": properties, **extra}, IDS, PARAMS)


def targets(result: Scan) -> list[tuple[str, str]]:
    return [(ref.target, ref.kind) for ref in result.references]


def test_ref_to_a_resource_is_a_reference() -> None:
    result = scan({"A": {"Ref": "Bucket"}})
    assert targets(result) == [("Bucket", "ref")]
    assert result.references[0].path == ("Properties", "A")


def test_ref_to_a_parameter_or_pseudo_parameter_is_nothing() -> None:
    result = scan({"A": {"Ref": "Env"}, "B": {"Ref": "AWS::Region"}, "C": {"Ref": "AWS::NoValue"}})
    assert result.references == ()
    assert result.unresolved == ()


def test_ref_to_a_name_that_is_nowhere_is_unresolved() -> None:
    result = scan({"A": {"Ref": "ServerlessRestApi"}})
    assert result.references == ()
    assert result.unresolved == ("ServerlessRestApi",)


def test_getatt_in_both_forms_names_the_resource() -> None:
    result = scan({"A": {"Fn::GetAtt": ["Queue", "Arn"]}, "B": {"Fn::GetAtt": "Bucket.Arn"}})
    assert sorted(targets(result)) == [("Bucket", "getatt"), ("Queue", "getatt")]


def test_getatt_keeps_everything_after_the_first_dot_out_of_the_name() -> None:
    result = scan({"A": {"Fn::GetAtt": "Bucket.Outputs.Name"}})
    assert targets(result) == [("Bucket", "getatt")]


def test_sub_finds_refs_and_attributes() -> None:
    result = scan({"A": {"Fn::Sub": "x-${Bucket}-${Queue.Arn}-${Env}-${AWS::Region}"}})
    assert sorted(targets(result)) == [("Bucket", "sub"), ("Queue", "sub")]
    assert result.unresolved == ()


def test_sub_escape_is_not_a_reference_but_double_dollar_is_not_an_escape() -> None:
    assert scan({"A": {"Fn::Sub": "echo ${!Bucket} done"}}).references == ()
    # CloudFormation has no `$$` escape: this is a dollar sign followed by the variable.
    assert targets(scan({"A": {"Fn::Sub": "price $${Bucket}"}})) == [("Bucket", "sub")]


def test_sub_variable_map_names_are_local_and_its_values_are_scanned() -> None:
    result = scan({"A": {"Fn::Sub": ["${Local}-${Bucket}", {"Local": {"Ref": "Queue"}}]}})
    assert sorted(targets(result)) == [("Bucket", "sub"), ("Queue", "ref")]
    assert result.unresolved == ()


def test_sub_with_an_unknown_name_is_unresolved() -> None:
    assert scan({"A": {"Fn::Sub": "${Nope.Arn}"}}).unresolved == ("Nope",)


def test_import_value_is_an_import_not_a_reference() -> None:
    result = scan({"A": {"Fn::ImportValue": "shared-vpc-id"}})
    assert result.references == ()
    assert result.imports == ("shared-vpc-id",)


def test_a_built_import_name_is_shown_as_its_text() -> None:
    result = scan({"A": {"Fn::ImportValue": {"Fn::Sub": "${Env}-vpc-id"}}})
    assert result.imports == ("${Env}-vpc-id",)
    other = scan({"A": {"Fn::ImportValue": {"Fn::Join": ["-", ["a", {"Ref": "Bucket"}]]}}})
    assert other.imports == ("<expression>",)
    assert targets(other) == [("Bucket", "ref")]


def test_both_branches_of_if_and_deep_lists_are_scanned() -> None:
    props = {
        "A": {"Fn::If": ["Cond", {"Ref": "Bucket"}, [{"x": {"Fn::GetAtt": ["Queue", "Arn"]}}]]}
    }
    assert sorted(targets(scan(props))) == [("Bucket", "ref"), ("Queue", "getatt")]


def test_paths_use_list_positions() -> None:
    result = scan({"VpcConfig": {"SubnetIds": [{"Ref": "Bucket"}, {"Ref": "Queue"}]}})
    assert [ref.path for ref in result.references] == [
        ("Properties", "VpcConfig", "SubnetIds", 0),
        ("Properties", "VpcConfig", "SubnetIds", 1),
    ]


def test_metadata_is_scanned_but_other_resource_keys_are_not() -> None:
    body = {
        "Type": "AWS::X::Y",
        "Metadata": {"init": {"Ref": "Bucket"}},
        "DependsOn": "Queue",
        "Condition": "Env",
        "UpdatePolicy": {"x": {"Ref": "Fn"}},
    }
    assert targets(scan_resource(body, IDS, PARAMS)) == [("Bucket", "ref")]


def test_a_transform_inside_a_resource_is_reported() -> None:
    assert scan({"A": {"Fn::Transform": {"Name": "AWS::Include"}}}).transforms == 1
    assert scan({"A": 1}).transforms == 0


def test_a_mapping_with_more_than_one_key_is_not_an_intrinsic() -> None:
    assert scan({"A": {"Ref": "Bucket", "Other": 1}}).references == ()


def test_the_result_does_not_depend_on_key_order() -> None:
    first = scan({"A": {"Ref": "Bucket"}, "B": {"Ref": "Queue"}})
    second = scan({"B": {"Ref": "Queue"}, "A": {"Ref": "Bucket"}})
    assert first == second


def test_properties_that_are_not_a_mapping_do_not_crash() -> None:
    assert scan_resource({"Type": "A", "Properties": "oops"}, IDS, PARAMS).references == ()
    assert scan_resource({"Type": "A", "Properties": None}, IDS, PARAMS).references == ()


def test_sub_variables_are_read_as_before() -> None:
    result = scan({"A": {"Fn::Sub": "x${Bucket}y${Queue.Arn}z${!Literal}w${}v${ Fn }"}})
    assert sorted(targets(result)) == [("Bucket", "sub"), ("Fn", "sub"), ("Queue", "sub")]


def test_an_unclosed_variable_is_ignored_and_an_inner_open_brace_stays_in_the_name() -> None:
    assert scan({"A": {"Fn::Sub": "${Bucket"}}).references == ()
    assert targets(scan({"A": {"Fn::Sub": "${${Queue}}"}})) == []


def test_a_string_of_open_variables_is_read_in_linear_time() -> None:
    import time

    started = time.perf_counter()
    scan({"A": {"Fn::Sub": "${" * 200_000}})
    scan({"A": {"Fn::Sub": "${a" * 100_000 + "}"}})
    assert time.perf_counter() - started < 1.5
