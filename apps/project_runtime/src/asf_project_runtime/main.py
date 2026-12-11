from typing import Literal

from fastapi import APIRouter, FastAPI
from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    """A passing health check."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "ok"}]})

    status: Literal["ok"] = Field(description="`ok`: the runtime is serving requests.")


# Routes any user of the project may call; everything outside this prefix is internal.
public = APIRouter(prefix="/public", tags=["public"])


@public.get(
    "/healthz",
    summary="Health check",
    description="`ok` while the runtime process runs.",
    responses={200: {"description": "The runtime is running."}},
)
async def healthz() -> HealthResponse:
    return HealthResponse(status="ok")


def create_app() -> FastAPI:
    app = FastAPI(
        title="ASF Project Runtime",
        description="A project's own API, reached through the control plane.",
    )
    app.include_router(public)
    return app
