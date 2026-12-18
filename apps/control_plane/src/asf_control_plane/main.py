from collections.abc import Iterator

from asf_http.logs import add_request_logging, bind_path_params, configure_logging
from asf_http.problems import add_problem_handlers
from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from asf_control_plane.admin.router import router as admin_router
from asf_control_plane.agents.router import router as agents_router
from asf_control_plane.dependencies import EngineDep, ResourcesDep, SandboxServiceDep
from asf_control_plane.health.router import router as health_router
from asf_control_plane.llm.router import router as llm_router
from asf_control_plane.projects.reconciler import Reconciler
from asf_control_plane.projects.router import router as projects_router
from asf_control_plane.responses import STATUS_CODES
from asf_control_plane.runtime.router import router as runtime_router
from asf_control_plane.settings import HostSettings, LogSettings
from asf_control_plane.web import web_ui

SERVICE = "control-plane"
LOCAL_HOSTS = ["127.0.0.1", "localhost"]

TAGS = [
    {"name": "health", "description": "Whether the service is up and ready to serve."},
    {"name": "llm", "description": "Model access through the gateway."},
    {"name": "projects", "description": "Projects and their lifecycle."},
    {"name": "runtime", "description": "Each project's own API, served by its runtime."},
    {"name": "agents", "description": "Agent definitions and the agents in each project."},
    {"name": "admin", "description": "Every provisioned resource, across projects."},
]


def run_reconciler(
    engine: EngineDep, resources: ResourcesDep, sandboxes: SandboxServiceDep
) -> Iterator[None]:
    reconciler = Reconciler(engine, resources, sandboxes)
    reconciler.start()
    try:
        yield
    finally:
        reconciler.stop()


def create_app() -> FastAPI:
    configure_logging(SERVICE, LogSettings.model_validate({}))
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
        dependencies=[Depends(bind_path_params), Depends(run_reconciler, scope="lifespan")],
    )
    # Last added runs first: the host check runs after the request id and access line are set up.
    if not HostSettings.model_validate({}).gateway_validates_host:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    add_request_logging(app)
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
