import re
from typing import Any

import pytest
from asf_control_plane.main import create_app

Spec = dict[str, Any]


@pytest.fixture(scope="module")
def spec() -> Spec:
    return create_app().openapi()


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
                assert problem.get("schema") and problem.get("example"), (
                    f"{where} {code} is not a problem with an example"
                )


def test_every_schema_and_field_is_described(spec: Spec) -> None:
    for name, schema in spec["components"]["schemas"].items():
        assert schema.get("description"), f"{name} is not described"
        for field, prop in schema.get("properties", {}).items():
            assert prop.get("description"), f"{name}.{field} is not described"
        if "next_cursor" not in schema.get("properties", {}):
            assert schema.get("examples"), f"{name} has no example"


def test_request_bodies_reject_unknown_fields(spec: Spec) -> None:
    for where, op in operations(spec):
        body = op.get("requestBody", {}).get("content", {}).get("application/json", {})
        if ref := body.get("schema", {}).get("$ref"):
            schema = spec["components"]["schemas"][ref.rsplit("/", 1)[-1]]
            assert schema.get("additionalProperties") is False, f"{where} accepts unknown fields"


# The contract describes what clients observe, never how it is built.
IMPLEMENTATION_TERMS = re.compile(r"\b(kubernetes|k8s|k3[ds]|namespaces?|clusters?|pods?)\b", re.I)


def texts(node: object, where: str = "") -> list[tuple[str, str]]:
    if isinstance(node, dict):
        return [
            found
            for key, value in node.items()
            for found in (
                [(f"{where}/{key}", value)]
                if key in {"summary", "description", "detail"} and isinstance(value, str)
                else texts(value, f"{where}/{key}")
            )
        ]
    if isinstance(node, list):
        return [
            found for index, item in enumerate(node) for found in texts(item, f"{where}/{index}")
        ]
    return []


def test_the_contract_names_no_implementation_details(spec: Spec) -> None:
    leaks = [f"{where}: {text}" for where, text in texts(spec) if IMPLEMENTATION_TERMS.search(text)]
    assert not leaks, "\n".join(leaks)
