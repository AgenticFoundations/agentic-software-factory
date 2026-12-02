import os

from fastapi import APIRouter, FastAPI

from asf_control_plane.routers import health, models

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")


def create_app() -> FastAPI:
    app = FastAPI(
        title="ASF Control Plane",
        version="0.0.0",
        description=(
            "The single control plane of the Agentic Software Factory. "
            "Runs sandbox actions for project runtimes and brokers model requests."
        ),
    )
    app.include_router(health.router)  # unversioned, for health checks

    api_v1 = APIRouter(prefix="/api/v1")
    api_v1.include_router(models.router)
    app.include_router(api_v1)
    return app
