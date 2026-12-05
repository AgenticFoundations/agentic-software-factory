import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import fastapi_problem_details
import pydantic_ai
from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi_problem_details import ProblemResponse

from asf_control_plane.dependencies import get_role_model_factory
from asf_control_plane.routers import admin, agents, health, llm, projects
from asf_control_plane.routers.responses import error_response

pydantic_ai.BANNER_ENABLED = False
log = logging.getLogger(__name__)

# Only local hosts until auth exists; blocks DNS-rebinding attacks from web pages.
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]

TAGS = [
    {"name": "health", "description": "Whether the service is up."},
    {"name": "llm", "description": "Model access through the gateway."},
    {"name": "projects", "description": "Projects and their lifecycle."},
    {"name": "agents", "description": "Agent definitions and the agents in each project."},
    {"name": "admin", "description": "Every provisioned resource, across projects."},
]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Load config at startup so a bad config fails immediately, not on the first request.
    app.dependency_overrides.get(get_role_model_factory, get_role_model_factory)()
    yield


async def internal_error(_: Request, exc: Exception) -> ProblemResponse:
    """Unexpected failures: details go to the log, never to the caller."""
    log.error("Unhandled error", exc_info=exc)
    return ProblemResponse(500, detail="Internal error.")


def create_app() -> FastAPI:
    app = FastAPI(
        title="ASF Control Plane",
        version="0.0.0",
        description=(
            "The single control plane of the Agentic Software Factory. "
            "Provisions projects (runtime and sandbox pool) and brokers model requests."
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
    fastapi_problem_details.init_app(app)  # every error is RFC 9457 problem details
    app.add_exception_handler(Exception, internal_error)
    app.router.responses["default"] = error_response(500, "Any other error.", "Internal error.")
    app.include_router(health.router)  # unversioned, for health checks

    api_v1 = APIRouter(prefix="/api/v1")
    api_v1.include_router(llm.router)
    api_v1.include_router(projects.router)
    api_v1.include_router(agents.router)
    api_v1.include_router(admin.router)
    app.include_router(api_v1)
    return app
