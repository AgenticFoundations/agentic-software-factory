"""OpenAPI documentation for error responses (RFC 9457 problem details)."""

from http import HTTPStatus
from typing import Any

from fastapi_problem_details import Problem

PROBLEM_SCHEMA = Problem.model_json_schema()


def error_response(status: int, description: str, detail: str | None = None) -> dict[str, Any]:
    """A problem response with its own example body; `detail` defaults to the description."""
    example = {
        "type": Problem.DEFAULT_TYPE,
        "title": HTTPStatus(status).phrase,
        "status": status,
        "detail": detail or description,
    }
    return {
        "description": description,
        "content": {"application/problem+json": {"schema": PROBLEM_SCHEMA, "example": example}},
    }
