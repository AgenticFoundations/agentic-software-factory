from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from asf_http.problems import add_problem_handlers
from fastapi import APIRouter, FastAPI

from asf_project_runtime.agents.service import get_model
from asf_project_runtime.api import agents, health, models, sandboxes
from asf_project_runtime.api.responses import STATUS_CODES
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner
from asf_project_runtime.settings import SandboxServiceSettings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Fail on missing gateway settings at startup, so the runtime never reports healthy without
    # them.
    app.state.model = get_model()
    # The only place that picks an implementation. Sandbox settings are checked per request, so
    # the runtime still starts without a sandbox service; malformed settings fail startup.
    app.state.sandbox_runner = OpenSandboxRunner(SandboxServiceSettings.model_validate({}))
    yield


# Routes any user of the project may call; everything outside this prefix is internal.
public = APIRouter(prefix="/public", tags=["public"])
public.include_router(health.router)
public.include_router(models.router)
public.include_router(agents.router)
public.include_router(sandboxes.router)


def create_app() -> FastAPI:
    app = FastAPI(
        title="ASF Project Runtime",
        description="A project's own API, reached through the control plane.",
        # Operation ids are handler names (`ask_model`), so generated clients get stable names.
        generate_unique_id_function=lambda route: route.name,
        lifespan=lifespan,
    )
    add_problem_handlers(app, STATUS_CODES)
    app.include_router(public)
    return app
