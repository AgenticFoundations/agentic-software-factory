from typing import Any

from fastapi_problem_details import Problem

from asf_control_plane.errors import ControlPlaneError

PROBLEM_SCHEMA = Problem.model_json_schema()
NOT_IMPLEMENTED_DETAIL = "Not implemented yet."


def error_response(
    status: int,
    description: str,
    detail: str | None = None,
    errors: list[dict[str, object]] | None = None,
) -> dict[str, Any]:
    example = Problem.from_status(status, detail=detail or description).model_dump(
        exclude_none=True
    )
    if errors:
        example["errors"] = errors
    return {
        "description": description,
        "content": {"application/problem+json": {"schema": PROBLEM_SCHEMA, "example": example}},
    }


def error_responses(
    described: dict[int, str | dict[str, Any]],
) -> dict[int | str, dict[str, Any]]:
    return {
        status: error_response(status, value) if isinstance(value, str) else value
        for status, value in sorted(described.items())
    }


def error_cases(description: str, *errors: type[ControlPlaneError]) -> dict[str, Any]:
    examples = {
        error.detail: {
            "value": Problem.from_status(error.status, detail=error.detail).model_dump(
                exclude_none=True
            )
        }
        for error in errors
    }
    return {
        "description": description,
        "content": {"application/problem+json": {"schema": PROBLEM_SCHEMA, "examples": examples}},
    }


def created_response(description: str) -> dict[str, Any]:
    return {
        "description": description,
        "headers": {
            "Location": {
                "description": "URL of the created resource.",
                "schema": {"type": "string"},
            }
        },
    }


NOT_IMPLEMENTED_RESPONSES = error_responses({501: NOT_IMPLEMENTED_DETAIL})

VALIDATION_ERROR_RESPONSE = error_response(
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
