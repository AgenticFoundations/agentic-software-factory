from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pydantic_ai
from fastapi import APIRouter, FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from asf_control_plane.dependencies import get_role_model_factory
from asf_control_plane.routers import health, llm

pydantic_ai.BANNER_ENABLED = False

# Only local hosts until auth exists; blocks DNS-rebinding attacks from web pages.
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Load config at startup so a bad config fails immediately, not on the first request.
    app.dependency_overrides.get(get_role_model_factory, get_role_model_factory)()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="ASF Control Plane",
        version="0.0.0",
        description=(
            "The single control plane of the Agentic Software Factory. "
            "Runs sandbox actions for project runtimes and brokers model requests."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    app.include_router(health.router)  # unversioned, for health checks

    api_v1 = APIRouter(prefix="/api/v1")
    api_v1.include_router(llm.router)
    app.include_router(api_v1)
    return app
