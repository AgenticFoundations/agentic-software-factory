from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import fastapi_problem_details
from fastapi import APIRouter, FastAPI, Request
from fastapi_problem_details import ProblemResponse

from asf_project_runtime.agents.service import get_model
from asf_project_runtime.api import agents, health, models, sandboxes
from asf_project_runtime.sandboxes.base import (
    NoSandboxesReadyError,
    NoSandboxReadyError,
    SandboxCommandFailedError,
    SandboxError,
    SandboxesNotSetUpError,
    SandboxServiceRejectedError,
    SandboxServiceUnreachableError,
    SandboxStoppedAnsweringError,
    UnknownSandboxError,
)
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxWorkspaces
from asf_project_runtime.settings import get_sandbox_settings


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Fail on missing gateway settings at startup, so the runtime never reports healthy without
    # them.
    get_model()
    # Chosen here, the only place that picks an implementation; missing sandbox settings are not
    # read until a request needs them, so the runtime still starts bare locally.
    _app.state.workspaces = OpenSandboxWorkspaces(get_sandbox_settings())
    yield


# Routes any user of the project may call; everything outside this prefix is internal.
public = APIRouter(prefix="/public", tags=["public"])
public.include_router(health.router)
public.include_router(models.router)
public.include_router(agents.router)
public.include_router(sandboxes.router)


async def handle_internal_error(_request: Request, _exc: Exception) -> ProblemResponse:
    return ProblemResponse(500, detail="Internal error.")


async def handle_sandbox_error(_request: Request, exc: Exception) -> ProblemResponse:
    statuses = {
        UnknownSandboxError: 404,
        NoSandboxReadyError: 409,
        NoSandboxesReadyError: 409,
        SandboxServiceRejectedError: 502,
        SandboxCommandFailedError: 502,
        SandboxesNotSetUpError: 503,
        SandboxServiceUnreachableError: 503,
        SandboxStoppedAnsweringError: 504,
    }
    status = statuses.get(type(exc))
    if status is None:
        return ProblemResponse(500, detail="Internal error.")
    return ProblemResponse(status, detail=str(exc))


def create_app() -> FastAPI:
    app = FastAPI(
        title="ASF Project Runtime",
        description="A project's own API, reached through the control plane.",
        # Operation ids are handler names (`ask_model`), so generated clients get stable names.
        generate_unique_id_function=lambda route: route.name,
        lifespan=lifespan,
    )
    fastapi_problem_details.init_app(app)
    # After init_app: replaces its catch-all, which returns the exception's text.
    app.add_exception_handler(Exception, handle_internal_error)
    app.add_exception_handler(SandboxError, handle_sandbox_error)
    app.include_router(public)
    return app
