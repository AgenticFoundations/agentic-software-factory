import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import fastapi_problem_details
from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi_problem_details import ProblemResponse

from asf_control_plane.dependencies import get_engine, get_role_model_factory
from asf_control_plane.routers import admin, agents, health, llm, projects
from asf_control_plane.routers.responses import (
    NOT_IMPLEMENTED_DETAIL,
    VALIDATION_ERROR_RESPONSE,
    error_response,
)

log = logging.getLogger(__name__)

# Only local hosts until auth exists; blocks DNS-rebinding attacks from web pages.
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

TAGS = [
    {"name": "health", "description": "Whether the service is up and ready to serve."},
    {"name": "llm", "description": "Model access through the gateway."},
    {"name": "projects", "description": "Projects and their lifecycle."},
    {"name": "agents", "description": "Agent definitions and the agents in each project."},
    {"name": "admin", "description": "Every provisioned resource, across projects."},
]


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Fail on bad config at startup. The engine connects lazily: a down database won't block it.
    get_role_model_factory()
    engine = get_engine()
    try:
        yield
    finally:
        engine.dispose()


async def handle_not_implemented(request: Request, exc: Exception) -> ProblemResponse:
    # Logged: a library's NotImplementedError would otherwise become a silent 501.
    log.warning("Not implemented: %s %s", request.method, request.url.path, exc_info=exc)
    return ProblemResponse(501, detail=NOT_IMPLEMENTED_DETAIL)


async def handle_internal_error(_request: Request, _exc: Exception) -> ProblemResponse:
    return ProblemResponse(500, detail="Internal error.")


def create_app() -> FastAPI:
    app = FastAPI(
        title="ASF Control Plane",
        version="0.0.0",
        description=(
            "The single control plane of the Agentic Software Factory. Provisions projects "
            "(runtime and sandbox pool) and brokers model requests. Enum values may gain new "
            "members; clients should handle values they don't know."
        ),
        contact={
            "name": "Agentic Software Factory",
            "url": "https://github.com/AgenticFoundations/agentic-software-factory",
        },
        servers=[{"url": "/", "description": "The host serving this document."}],
        openapi_tags=TAGS,
        lifespan=lifespan,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    fastapi_problem_details.init_app(app)
    app.add_exception_handler(NotImplementedError, handle_not_implemented)
    # After init_app: replaces its catch-all, which can leak exception text.
    app.add_exception_handler(Exception, handle_internal_error)
    # After init_app: replaces the library's generic "Problem" description.
    app.router.responses["default"] = error_response(500, "Any other error.", "Internal error.")
    app.include_router(health.router)

    api_v1 = APIRouter(prefix="/api/v1", responses={422: VALIDATION_ERROR_RESPONSE})
    api_v1.include_router(llm.router)
    api_v1.include_router(projects.router)
    api_v1.include_router(agents.router)
    api_v1.include_router(admin.router)
    app.include_router(api_v1)
    return app
