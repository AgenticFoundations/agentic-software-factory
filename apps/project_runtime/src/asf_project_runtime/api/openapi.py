from typing import Any

from fastapi import FastAPI
from pydantic import TypeAdapter

from asf_project_runtime.interactions.catalog import INTERACTIONS


def add_interaction_schemas(app: FastAPI) -> None:
    """Publish every interaction's request and response as component schemas in the app's OpenAPI.

    No route takes or returns them directly: a request arrives as a tool call's arguments and a
    response goes back as its result, so clients would otherwise never see their shapes. Each one
    is marked `x-interaction` with its tool's name and whether it is the request or the response.
    """
    openapi = app.openapi

    def with_interactions() -> dict[str, Any]:
        spec = openapi()
        spec["components"]["schemas"].update(_schemas())
        return spec

    app.openapi = with_interactions


def _schemas() -> dict[str, Any]:
    schemas: dict[str, Any] = {}
    for kind in INTERACTIONS.values():
        refs, generated = TypeAdapter.json_schemas(
            [("request", "serialization", kind.request), ("response", "validation", kind.response)],
            ref_template="#/components/schemas/{model}",
        )
        schemas |= {
            name: schema | {"externalDocs": kind.docs}
            for name, schema in generated["$defs"].items()
        }
        for (part, _), ref in refs.items():
            name = ref["$ref"].rsplit("/", 1)[-1]
            schemas[name]["x-interaction"] = {"tool": kind.tool_name, "part": part}
    return schemas
