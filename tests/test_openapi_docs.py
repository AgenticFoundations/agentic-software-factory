"""Enforce that every endpoint and schema field is documented in OpenAPI."""

from typing import Any

from asf_control_plane.main import create_app

SPEC = create_app().openapi()
SCHEMAS: dict[str, Any] = SPEC["components"]["schemas"]


def test_api_has_contact_servers_and_described_tags() -> None:
    assert SPEC["info"].get("contact"), "info has no contact"
    assert SPEC.get("servers"), "no servers"
    defined = {tag["name"]: tag.get("description") for tag in SPEC.get("tags", [])}
    for path, methods in SPEC["paths"].items():
        for method, op in methods.items():
            for tag in op.get("tags", []):
                assert defined.get(tag), f"{method.upper()} {path} tag {tag!r} has no description"


def returns_a_page(op: dict[str, Any]) -> bool:
    ref = op["responses"].get("200", {}).get("content", {}).get("application/json", {})
    name = ref.get("schema", {}).get("$ref", "").rsplit("/", 1)[-1]
    return "next_cursor" in SCHEMAS.get(name, {}).get("properties", {})


def test_every_operation_is_documented() -> None:
    for path, methods in SPEC["paths"].items():
        for method, op in methods.items():
            where = f"{method.upper()} {path}"
            assert op.get("summary"), f"{where} has no summary"
            assert op.get("description"), f"{where} has no description"
            params = {param["name"] for param in op.get("parameters", [])}
            if returns_a_page(op):
                assert {"limit", "cursor"} <= params, f"{where} returns a page without limit/cursor"
            takes_input = bool(params) or "requestBody" in op
            assert ("422" in op["responses"]) == takes_input, f"{where} 422 doesn't match its input"
            for code, resp in op["responses"].items():
                assert resp.get("description"), f"{where} response {code} has no description"
                body = resp.get("content", {}).get("application/json", {})
                assert body.get("schema", {}).get("type") != "array", (
                    f"{where} lists without a page"
                )
                if not code.startswith("2"):
                    body = resp.get("content", {}).get("application/problem+json", {})
                    assert body.get("schema"), f"{where} response {code} is not a problem"
                    assert body.get("example"), f"{where} response {code} has no example"
                if code == "201":
                    assert "Location" in resp.get("headers", {}), f"{where} 201 has no Location"
            for param in op.get("parameters", []):
                assert param.get("description"), f"{where} param {param['name']} undocumented"


def test_every_schema_field_is_documented() -> None:
    for name, schema in SCHEMAS.items():
        assert schema.get("description"), f"{name} has no description (add a docstring)"
        for field, prop in schema.get("properties", {}).items():
            assert prop.get("description"), f"{name}.{field} has no description"
            assert prop.get("examples"), f"{name}.{field} has no examples"
