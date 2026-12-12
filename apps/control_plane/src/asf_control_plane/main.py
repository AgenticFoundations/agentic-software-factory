from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import fastapi_problem_details
import structlog
from asgi_correlation_id import CorrelationIdMiddleware, correlation_id
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi_problem_details import ProblemResponse
from pydantic_settings import BaseSettings, SettingsConfigDict

from asf_control_plane.admin.router import router as admin_router
from asf_control_plane.agents.router import router as agents_router
from asf_control_plane.dependencies import (
    RuntimeSettings,
    get_engine,
    get_resources,
    get_role_model_factory,
    get_runtime_gateway,
    get_runtime_sandbox_service,
    get_sandbox_provider,
    get_sandbox_service,
)
from asf_control_plane.errors import ControlPlaneError
from asf_control_plane.health.router import router as health_router
from asf_control_plane.llm.router import router as llm_router
from asf_control_plane.logs import AccessLogMiddleware, bind_path_params, configure_logging
from asf_control_plane.projects.reconciler import Reconciler
from asf_control_plane.projects.router import router as projects_router
from asf_control_plane.responses import (
    NOT_IMPLEMENTED_DETAIL,
    error_response,
)
from asf_control_plane.runtime.router import router as runtime_router
from asf_control_plane.web import web_ui

log = structlog.stdlib.get_logger(__name__)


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
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Fail on bad config at startup. The engine connects lazily: a down database won't block it.
    get_role_model_factory()
    RuntimeSettings()
    get_runtime_gateway()
    get_sandbox_service()
    get_runtime_sandbox_service()
    engine = get_engine()
    reconciler = Reconciler(engine, get_resources, get_sandbox_provider)
    reconciler.start()
    try:
        yield
    finally:
        reconciler.stop()
        engine.dispose()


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


async def handle_control_plane_error(_request: Request, exc: Exception) -> ProblemResponse:
    if not isinstance(exc, ControlPlaneError):
        raise exc
    return ProblemResponse(exc.status, detail=exc.detail)


async def handle_internal_error(_request: Request, _exc: Exception) -> ProblemResponse:
    # Runs outside all middleware, so the request id header is added here.
    return ProblemResponse(
        500, detail="Internal error.", headers={"X-Request-ID": correlation_id.get() or ""}
    )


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
    fastapi_problem_details.init_app(app)
    app.add_exception_handler(NotImplementedError, handle_not_implemented)
    app.add_exception_handler(ControlPlaneError, handle_control_plane_error)
    # After init_app: replaces its catch-all, which can leak exception text.
    app.add_exception_handler(Exception, handle_internal_error)
    # After init_app: replaces the library's generic "Problem" description.
    app.router.responses["default"] = error_response(500, "Any other error.", "Internal error.")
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
