from asf_http.api import CONTACT, SERVERS
from asf_http.problems import add_problem_handlers
from asf_http.request_logging import add_request_logging, bind_path_params
from asf_logging.config import configure_logging
from fastapi import APIRouter, Depends, FastAPI

from asf_project_runtime.api import agents, chats, events, health, loop, questions, tasks
from asf_project_runtime.api.openapi import add_interaction_schemas
from asf_project_runtime.api.responses import STATUS_CODES
from asf_project_runtime.settings import LogSettings

SERVICE = "project-runtime"

# Routes any user of the project may call; everything outside this prefix is internal.
public = APIRouter(prefix="/public", tags=["public"])
public.include_router(health.router)
public.include_router(agents.router)
public.include_router(chats.router)
public.include_router(questions.router)
public.include_router(tasks.router)
public.include_router(events.router)


def create_app() -> FastAPI:
    configure_logging(SERVICE, LogSettings.model_validate({}))
    app = FastAPI(
        title="ASF Project Runtime",
        description="A project's own API, reached through the control plane.",
        # Operation ids are the handler names, so generated clients get stable names.
        generate_unique_id_function=lambda route: route.name,
        contact=CONTACT,
        servers=SERVERS,
        openapi_tags=[
            {"name": "public", "description": "What any user of the project may call."},
            {"name": "work loop", "description": "The agents' work, for the control plane."},
        ],
        dependencies=[Depends(bind_path_params)],
    )
    add_request_logging(app)
    add_problem_handlers(app, STATUS_CODES)
    app.include_router(public)
    app.include_router(loop.router)
    add_interaction_schemas(app)
    return app
