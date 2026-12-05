"""OpenAPI documentation for error responses (RFC 9457 problem details)."""

from typing import Any

from fastapi_problem_details import Problem

PROBLEM_SCHEMA = Problem.model_json_schema()


def error_response(
    status: int, description: str, detail: str | None = None, **extra: Any
) -> dict[str, Any]:
    """A problem response with its own example body; `detail` defaults to the description."""
    example = Problem.from_status(status, detail=detail or description, **extra)
    return {
        "description": description,
        "content": {
            "application/problem+json": {
                "schema": PROBLEM_SCHEMA,
                "example": example.model_dump(exclude_none=True),
            }
        },
    }


def errors(described: dict[int, str]) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses` for each error status and its description."""
    return {
        status: error_response(status, description) for status, description in described.items()
    }


VALIDATION_ERROR = error_response(
    422,
    "Invalid input. `errors` lists each invalid field.",
    "Request validation failed",
    errors=[
        {
            "type": "greater_than_equal",
            "loc": ["query", "limit"],
            "msg": "Input should be greater than or equal to 1",
            "input": "0",
        }
    ],
)
