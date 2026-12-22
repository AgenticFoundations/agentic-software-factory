import json
import re
from typing import Any

import pytest
from asf_control_plane.main import create_app
from asf_project_runtime.main import create_app as create_runtime_app
from jsonschema import Draft202012Validator

Spec = dict[str, Any]
HANDLER_NAME = re.compile(r"[a-z][a-z0-9_]*")


@pytest.fixture(
    scope="module",
    params=[
        pytest.param(create_app, id="control-plane"),
        pytest.param(create_runtime_app, id="runtime"),
    ],
)
def spec(request: pytest.FixtureRequest) -> Spec:
    return request.param().openapi()


def own_schemas(spec: Spec) -> dict[str, dict[str, Any]]:
    # A library's models are documented where they are defined, which `externalDocs` names.
    return {
        name: schema
        for name, schema in spec["components"]["schemas"].items()
        if "externalDocs" not in schema
    }


def operations(spec: Spec) -> list[tuple[str, dict[str, Any]]]:
    return [
        (f"{method.upper()} {path}", op)
        for path, methods in spec["paths"].items()
        for method, op in methods.items()
    ]


def returns_a_page(spec: Spec, op: dict[str, Any]) -> bool:
    body = op["responses"].get("200", {}).get("content", {}).get("application/json", {})
    name = body.get("schema", {}).get("$ref", "").rsplit("/", 1)[-1]
    return "next_cursor" in spec["components"]["schemas"].get(name, {}).get("properties", {})


def test_api_has_contact_servers_and_described_tags(spec: Spec) -> None:
    assert spec["info"].get("contact")
    assert spec.get("servers")
    described = {tag["name"] for tag in spec.get("tags", []) if tag.get("description")}
    for where, op in operations(spec):
        assert set(op.get("tags", [])) <= described, f"{where} uses an undescribed tag"


def test_operations_follow_the_conventions(spec: Spec) -> None:
    for where, op in operations(spec):
        assert op.get("summary") and op.get("description"), f"{where} is not described"
        for param in op.get("parameters", []):
            assert param.get("description"), f"{where} parameter {param['name']} is undescribed"
        params = {param["name"] for param in op.get("parameters", [])}
        takes_input = bool(params) or "requestBody" in op
        assert ("422" in op["responses"]) == takes_input, f"{where} 422 doesn't match its input"
        if returns_a_page(spec, op):
            assert {"limit", "cursor"} <= params, f"{where} returns a page without limit/cursor"
        for code, resp in op["responses"].items():
            body = resp.get("content", {}).get("application/json", {})
            assert body.get("schema", {}).get("type") != "array", f"{where} lists without a page"
            if code == "201":
                assert "Location" in resp.get("headers", {}), f"{where} 201 has no Location"
            if not code.startswith("2"):
                problem = resp.get("content", {}).get("application/problem+json", {})
                assert problem.get("schema") and (
                    problem.get("example") or problem.get("examples")
                ), f"{where} {code} is not a problem with an example"


def test_operation_ids_are_handler_names(spec: Spec) -> None:
    ids = [op["operationId"] for _, op in operations(spec)]
    assert len(ids) == len(set(ids))
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            assert HANDLER_NAME.fullmatch(op["operationId"]), f"{method} {path}"
            default_suffix = f"{re.sub(r'\W', '_', path)}_{method}"
            assert not op["operationId"].endswith(default_suffix), f"{method} {path}"


def test_every_schema_and_field_is_described(spec: Spec) -> None:
    for name, schema in own_schemas(spec).items():
        assert schema.get("description"), f"{name} is not described"
        for field, prop in schema.get("properties", {}).items():
            assert prop.get("description"), f"{name}.{field} is not described"


def holds_objects(spec: Spec, prop: dict[str, Any]) -> bool:
    ref = prop.get("$ref") or prop.get("items", {}).get("$ref", "")
    name = ref.rsplit("/", 1)[-1]
    return "properties" in spec["components"]["schemas"].get(name, {})


def examples(prop: dict[str, Any]) -> list[tuple[dict[str, Any], Any]]:
    branches = [prop, *prop.get("anyOf", [])]
    return [(branch, example) for branch in branches for example in branch.get("examples", [])]


def fields(spec: Spec) -> list[tuple[str, dict[str, Any]]]:
    found = [
        (f"{name}.{field}", prop)
        for name, schema in own_schemas(spec).items()
        for field, prop in schema.get("properties", {}).items()
        if not holds_objects(spec, prop)
    ]
    return found + [
        (f"{where} {param['name']}", param["schema"])
        for where, op in operations(spec)
        for param in op.get("parameters", [])
    ]


def test_examples_are_on_fields_not_objects(spec: Spec) -> None:
    for name, schema in own_schemas(spec).items():
        assert "examples" not in schema, f"{name} has an object example"
    for where, prop in fields(spec):
        assert examples(prop), f"{where} has no example"


def test_every_example_is_valid_for_its_field(spec: Spec) -> None:
    for where, prop in fields(spec):
        for schema, example in examples(prop):
            validator = Draft202012Validator(
                {**schema, "components": spec["components"]},
                format_checker=Draft202012Validator.FORMAT_CHECKER,
            )
            assert validator.is_valid(example), f"{where} example {example!r} is invalid"


def test_request_bodies_reject_unknown_fields(spec: Spec) -> None:
    for where, op in operations(spec):
        body = op.get("requestBody", {}).get("content", {}).get("application/json", {})
        if ref := body.get("schema", {}).get("$ref"):
            schema = spec["components"]["schemas"][ref.rsplit("/", 1)[-1]]
            assert schema.get("additionalProperties") is False, f"{where} accepts unknown fields"


IMPLEMENTATION_TERMS = re.compile(r"\b(kubernetes|k8s|k3[ds]|namespaces?|clusters?|pods?)\b", re.I)


def test_the_contract_names_no_implementation_details(spec: Spec) -> None:
    text = json.dumps(spec)
    leaks = [
        text[max(0, m.start() - 60) : m.end() + 20] for m in IMPLEMENTATION_TERMS.finditer(text)
    ]
    assert not leaks, "\n".join(leaks)
