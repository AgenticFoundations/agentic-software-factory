from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from asf_control_plane.dependencies import RuntimeAccessDep, RuntimeHttpDep, get_session
from asf_control_plane.params import ProjectIdPath
from asf_control_plane.projects.errors import ProjectNotFoundError
from asf_control_plane.responses import VALIDATION_ERROR_RESPONSE, error_responses
from asf_control_plane.runtime import service
from asf_control_plane.runtime.errors import (
    RuntimeDeletedError,
    RuntimePathError,
    RuntimeUnavailableError,
)

router = APIRouter(prefix="/projects/{project_id}/runtime", tags=["runtime"])

RuntimePath = Annotated[
    str,
    Path(
        description="Path of one of the runtime's public routes, without the `/public` prefix "
        "(the runtime's `/public/healthz` is `healthz`). Can't contain `.` or `..` segments.",
        examples=["healthz"],
    ),
]


async def project_runtime_url(
    project_id: ProjectIdPath,
    # Released once the handler returns, before the response streams: a stream can last minutes.
    session: Annotated[Session, Depends(get_session, scope="function")],
    runtimes: RuntimeAccessDep,
) -> str:
    slug = await run_in_threadpool(service.runtime_slug, session, project_id)
    return runtimes.url(slug)


async def forward_to_runtime(
    runtime_path: RuntimePath,
    request: Request,
    runtime_url: Annotated[str, Depends(project_runtime_url)],
    http: RuntimeHttpDep,
) -> StreamingResponse:
    return await service.forward(request, http, runtime_url, runtime_path)


# One operation per method, each with its own operation id, for generated clients.
for method in ["GET", "POST", "PUT", "PATCH", "DELETE"]:
    router.add_api_route(
        "/{runtime_path:path}",
        forward_to_runtime,
        methods=[method],
        name=f"runtime_{method.lower()}",
        summary=f"{method} to the project's runtime",
        description=(
            "Forwards the request to the project's runtime, in any state but deleting or deleted,"
            " and streams its response back as it arrives, so server-sent events pass through "
            "unbuffered. The body and query string go through unchanged. Only content headers "
            "(`Accept`, `Content-Type`, `Last-Event-ID`, conditional and caching headers) are "
            "forwarded, never credentials or cookies; responses keep only content and caching "
            "headers and are sandboxed (`Content-Security-Policy: sandbox`). What each route does"
            " is in the runtime's own API, which depends on the project's `harness_version`."
        ),
        responses={
            200: {
                "description": "The runtime's response. Any status can come back from the "
                "runtime itself; only the errors below are the control plane's."
            },
            **error_responses(
                {
                    400: RuntimePathError.detail,
                    404: ProjectNotFoundError.detail,
                    409: RuntimeDeletedError.detail,
                    422: VALIDATION_ERROR_RESPONSE,
                    503: RuntimeUnavailableError.detail,
                }
            ),
        },
    )
