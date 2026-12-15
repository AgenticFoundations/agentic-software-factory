from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import fastapi_problem_details
from fastapi import APIRouter, FastAPI, Request
from fastapi_problem_details import ProblemResponse

from asf_project_runtime.agents.service import ModelError, get_model
from asf_project_runtime.api import agents, errors, health, models, sandboxes
from asf_project_runtime.sandboxes.base import SandboxError
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner
from asf_project_runtime.settings import get_sandbox_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Fail on missing gateway settings at startup, so the runtime never reports healthy without
    # them.
    app.state.model = get_model()
    # The only place that picks an implementation. Sandbox settings are checked per request, so
    # the runtime still starts without a sandbox service; malformed settings fail startup.
    app.state.sandbox_runner = OpenSandboxRunner(get_sandbox_settings())
    yield


# Routes any user of the project may call; everything outside this prefix is internal.
public = APIRouter(prefix="/public", tags=["public"])
public.include_router(health.router)
public.include_router(models.router)
public.include_router(agents.router)
public.include_router(sandboxes.router)


async def handle_internal_error(_request: Request, _exc: Exception) -> ProblemResponse:
    return ProblemResponse(500, detail="Internal error.")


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
    app.add_exception_handler(SandboxError, errors.handle_role_error)
    app.add_exception_handler(ModelError, errors.handle_role_error)
    app.include_router(public)
    return app
