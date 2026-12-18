from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from asf_http.problems import add_problem_handlers
from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic_settings import BaseSettings, SettingsConfigDict

from asf_control_plane.admin.router import router as admin_router
from asf_control_plane.agents.router import router as agents_router
from asf_control_plane.dependencies import shared_objects
from asf_control_plane.health.router import router as health_router
from asf_control_plane.llm.router import router as llm_router
from asf_control_plane.logs import AccessLogMiddleware, bind_path_params, configure_logging
from asf_control_plane.projects.reconciler import Reconciler
from asf_control_plane.projects.router import router as projects_router
from asf_control_plane.responses import STATUS_CODES
from asf_control_plane.runtime.router import router as runtime_router
from asf_control_plane.web import web_ui

LOCAL_HOSTS = ["127.0.0.1", "localhost"]


class HostSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_")

    # Unless a gateway in front already refuses unknown Host headers, only local hosts are served,
    # which blocks DNS-rebinding attacks from web pages.
    gateway_validates_host: bool = False


TAGS = [
    {"name": "health", "description": "Whether the service is up and ready to serve."},
    {"name": "llm", "description": "Model access through the gateway."},
    {"name": "projects", "description": "Projects and their lifecycle."},
    {"name": "runtime", "description": "Each project's own API, served by its runtime."},
    {"name": "agents", "description": "Agent definitions and the agents in each project."},
    {"name": "admin", "description": "Every provisioned resource, across projects."},
]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with shared_objects(app):
        reconciler = Reconciler(app.state.engine, app.state.resources, app.state.sandbox_service)
        reconciler.start()
        try:
            yield
        finally:
            reconciler.stop()


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="ASF Control Plane",
        # Operation ids are handler names (`list_projects`), so generated clients get stable names.
        generate_unique_id_function=lambda route: route.name,
        version="0.0.0",
        description=(
            "The single control plane of the Agentic Software Factory. Provisions projects "
            "(runtime and sandbox pool) and forwards users to them. Enum values may gain new "
            "members; clients should handle values they don't know."
        ),
        contact={
            "name": "Agentic Software Factory",
            "url": "https://github.com/AgenticFoundations/agentic-software-factory",
        },
        servers=[{"url": "/", "description": "The host serving this document."}],
        openapi_tags=TAGS,
        lifespan=lifespan,
        dependencies=[Depends(bind_path_params)],
    )
    # Last added runs first: the request id is set before the access line and host check.
    if not HostSettings().gateway_validates_host:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(CorrelationIdMiddleware)
    add_problem_handlers(app, STATUS_CODES)
    app.include_router(health_router)

    api_v1 = APIRouter(prefix="/api/v1")
    api_v1.include_router(llm_router)
    api_v1.include_router(projects_router)
    api_v1.include_router(runtime_router)
    api_v1.include_router(agents_router)
    api_v1.include_router(admin_router)
    app.include_router(api_v1)
    # Not a mount: the router still answers 405s and trailing-slash redirects first.
    if serve_web_ui := web_ui():
        app.add_exception_handler(404, serve_web_ui)
    return app
