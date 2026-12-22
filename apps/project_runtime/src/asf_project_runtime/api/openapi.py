from typing import Any

from fastapi import FastAPI
from pydantic import TypeAdapter

from asf_project_runtime.interactions.kinds import INTERACTIONS

TAKEN = "The OpenAPI document already has schemas named {names}."


def add_interaction_schemas(app: FastAPI) -> None:
    """Publish every interaction's request and response as component schemas in the app's OpenAPI.

    No route takes or returns them directly: a request arrives as a tool call's arguments and a
    response goes back as its result, so clients would otherwise never see their shapes. Every
    schema they bring is marked `x-interaction` with its tool's name; the request and the response
    themselves also say which `part` they are.
    """
    openapi = app.openapi

    def with_interactions() -> dict[str, Any]:
        # The app keeps the document it builds first, so the schemas are added once.
        if app.openapi_schema is None:
            existing = openapi()["components"]["schemas"]
            added = _schemas()
            if taken := sorted(existing.keys() & added.keys()):
                raise ValueError(TAKEN.format(names=", ".join(taken)))
            existing.update(added)
        return openapi()

    app.openapi = with_interactions


def _schemas() -> dict[str, Any]:
    schemas: dict[str, Any] = {}
    for kind in INTERACTIONS.values():
        refs, generated = TypeAdapter.json_schemas(
            [("request", "serialization", kind.request), ("response", "validation", kind.response)],
            ref_template="#/components/schemas/{model}",
        )
        schemas |= {
            name: schema | {"x-interaction": {"tool": kind.tool_name}}
            for name, schema in generated["$defs"].items()
        }
        for (part, _), ref in refs.items():
            name = ref["$ref"].rsplit("/", 1)[-1]
            schemas[name] |= {
                "x-interaction": {"tool": kind.tool_name, "part": part},
                "externalDocs": kind.docs,
            }
    return schemas
