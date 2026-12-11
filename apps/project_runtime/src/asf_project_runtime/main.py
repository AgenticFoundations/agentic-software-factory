import os
from functools import lru_cache
from typing import Annotated, Literal

import structlog
from asf_model_client import build_model, load_config
from fastapi import APIRouter, Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior
from pydantic_ai.models import Model

log = structlog.stdlib.get_logger(__name__)


class HealthResponse(BaseModel):
    """A passing health check."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "ok"}]})

    status: Literal["ok"] = Field(description="`ok`: the runtime is serving requests.")


class AskRequest(BaseModel):
    """A question for the project's default model."""

    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"prompt": "Reply with one word: pong"}]}
    )

    prompt: str = Field(
        min_length=1,
        max_length=4000,  # a check, not a chat: bounds what one call can spend
        description="Text sent to the model.",
    )


class AskResponse(BaseModel):
    """The model's answer."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"output": "pong", "model_alias": "local-coder"}]}
    )

    output: str = Field(description="The model's answer.")
    model_alias: str = Field(description="Gateway alias of the model that answered.")


@lru_cache
def get_model() -> Model:
    # Gateway address and key come from the environment (ASF_LLM_*), which the project's Secret
    # fills in the cluster.
    return build_model(load_config(os.environ.get("ASF_CONFIG_PATH", "config/asf.yaml")))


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


@public.post(
    "/ask-model",
    summary="Ask the model a question",
    description=(
        "Sends one prompt straight to the LLM gateway with the project's key and returns the "
        "answer. Checks that this runtime can reach the gateway."
    ),
    responses={
        200: {"description": "The model answered."},
        502: {"description": "The gateway refused the request or the model gave no answer."},
    },
)
async def ask_model(body: AskRequest, model: Annotated[Model, Depends(get_model)]) -> AskResponse:
    try:
        result = await Agent(model).run(body.prompt)
    except (ModelAPIError, UnexpectedModelBehavior) as exc:
        # Only the type: gateway error bodies can echo the prompt.
        log.warning("model_request_failed", log_id="c41e9d", error_type=type(exc).__name__)
        raise HTTPException(502, "The model could not answer.") from exc
    return AskResponse(output=result.output, model_alias=model.model_name)


def create_app() -> FastAPI:
    app = FastAPI(
        title="ASF Project Runtime",
        description="A project's own API, reached through the control plane.",
    )
    app.include_router(public)
    return app
