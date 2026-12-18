from collections import defaultdict
from collections.abc import Mapping
from typing import Any, ClassVar, NamedTuple

import fastapi_problem_details
import structlog
from asgi_correlation_id import correlation_id
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi_problem_details import Problem, ProblemResponse

log = structlog.stdlib.get_logger(__name__)

PROBLEM_JSON = "application/problem+json"
PROBLEM_SCHEMA = Problem.model_json_schema()
NOT_IMPLEMENTED_DETAIL = "Not implemented yet."
INTERNAL_ERROR_DETAIL = "Internal error."


class ServiceError(Exception):
    """An error its client sees; its HTTP status comes from the app's status table."""

    detail: ClassVar[str]


type StatusCodes = Mapping[type[ServiceError], int]
type DocumentedError = type[ServiceError] | type[RequestValidationError] | type[NotImplementedError]


def problem_example(status: int, detail: str, **extra: object) -> dict[str, Any]:
    return Problem.from_status(status, detail=detail).model_dump(exclude_none=True) | extra


class ErrorDoc(NamedTuple):
    status: int
    description: str
    example: dict[str, Any]


STANDARD_ERRORS: dict[type[Exception], ErrorDoc] = {
    RequestValidationError: ErrorDoc(
        422,
        "Invalid input. `errors` lists each invalid field.",
        problem_example(
            422,
            "Request validation failed",
            errors=[
                {
                    "type": "greater_than_equal",
                    "loc": ["query", "limit"],
                    "msg": "Input should be greater than or equal to 1",
                    "input": "0",
                }
            ],
        ),
    ),
    NotImplementedError: ErrorDoc(
        501,
        NOT_IMPLEMENTED_DETAIL,
        problem_example(501, NOT_IMPLEMENTED_DETAIL),
    ),
}


def problem_response(cases: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    descriptions = [description for description, _ in cases]
    return {
        "description": descriptions[0]
        if len(descriptions) == 1
        else "\n".join(f"- {description}" for description in descriptions),
        "content": {
            PROBLEM_JSON: {
                "schema": PROBLEM_SCHEMA,
                "examples": {description: {"value": example} for description, example in cases},
            }
        },
    }


def error_responses(
    status_codes: StatusCodes, *errors: DocumentedError
) -> dict[int | str, dict[str, Any]]:
    cases: dict[int, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for error in errors:
        if issubclass(error, ServiceError):
            status = status_codes[error]
            cases[status].append((error.detail, problem_example(status, error.detail)))
        else:
            doc = STANDARD_ERRORS[error]
            cases[doc.status].append((doc.description, doc.example))
    return {status: problem_response(found) for status, found in sorted(cases.items())}


def add_problem_handlers(app: FastAPI, status_codes: StatusCodes) -> None:
    """Every error becomes RFC 9457 problem details; unexpected ones never show their text."""

    async def handle_service_error(_request: Request, exc: Exception) -> ProblemResponse:
        if not isinstance(exc, ServiceError):
            raise exc
        return ProblemResponse(status_codes[type(exc)], detail=exc.detail)

    fastapi_problem_details.init_app(app)
    app.add_exception_handler(ServiceError, handle_service_error)
    app.add_exception_handler(NotImplementedError, handle_not_implemented)
    # After init_app: replaces its catch-all, which can leak exception text.
    app.add_exception_handler(Exception, handle_internal_error)
    # After init_app: replaces the library's generic "Problem" description.
    app.router.responses["default"] = problem_response(
        [("Any other error.", problem_example(500, INTERNAL_ERROR_DETAIL))]
    )


async def handle_not_implemented(request: Request, exc: Exception) -> ProblemResponse:
    # Logged: a library's NotImplementedError would otherwise become a silent 501.
    log.warning(
        "endpoint_not_implemented",
        log_id="9ad72a",
        method=request.method,
        path=request.url.path,
        exc_info=exc,
    )
    return ProblemResponse(501, detail=NOT_IMPLEMENTED_DETAIL)


async def handle_internal_error(_request: Request, _exc: Exception) -> ProblemResponse:
    # Runs outside all middleware, so the request id header, when there is one, is added here.
    request_id = correlation_id.get()
    return ProblemResponse(
        500,
        detail=INTERNAL_ERROR_DETAIL,
        headers={"X-Request-ID": request_id} if request_id else None,
    )
