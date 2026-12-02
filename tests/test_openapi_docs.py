"""Enforce that every endpoint and schema field is documented in OpenAPI."""

from typing import Any

from asf_control_plane.main import create_app

SPEC = create_app().openapi()
FRAMEWORK_SCHEMAS = {"HTTPValidationError", "ValidationError"}


def test_every_operation_is_documented() -> None:
    for path, methods in SPEC["paths"].items():
        for method, op in methods.items():
            where = f"{method.upper()} {path}"
            assert op.get("summary"), f"{where} has no summary"
            assert op.get("description"), f"{where} has no description"
            for code, resp in op["responses"].items():
                assert resp.get("description"), f"{where} response {code} has no description"
                if not code.startswith("2"):
                    assert resp.get("content"), f"{where} response {code} has no error model"
            for param in op.get("parameters", []):
                assert param.get("description"), f"{where} param {param['name']} undocumented"


def test_every_schema_field_is_documented() -> None:
    schemas: dict[str, Any] = SPEC["components"]["schemas"]
    for name, schema in schemas.items():
        if name in FRAMEWORK_SCHEMAS:
            continue
        assert schema.get("description"), f"{name} has no description (add a docstring)"
        for field, prop in schema.get("properties", {}).items():
            assert prop.get("description"), f"{name}.{field} has no description"
            assert prop.get("examples"), f"{name}.{field} has no examples"
