import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated, Literal
from uuid import UUID

import fastapi_problem_details
import structlog
from asf_model_client import TEMPORARY_ERRORS, build_model, load_config
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi_problem_details import ProblemResponse
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelAPIError, OutputTokenLimitExceeded, UnexpectedModelBehavior
from pydantic_ai.models import Model

from asf_project_runtime import agents, sandboxes

log = structlog.stdlib.get_logger(__name__)


class HealthResponse(BaseModel):
    """A passing health check."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "ok"}]})

    status: Literal["ok"] = Field(description="`ok`: the runtime is serving requests.")


class AskRequest(BaseModel):
    """A question for the project's default model."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"prompt": "Reply with one word: pong", "max_tokens": 1024}]
        },
    )

    prompt: str = Field(
        min_length=1,
        max_length=4000,  # one question, not a conversation
        description="Text sent to the model.",
    )
    max_tokens: int = Field(
        default=1024,
        gt=0,
        le=4096,  # bounds what one call can generate on the shared gateway
        description="Generation limit. Reasoning models spend tokens thinking, so small "
        "values may leave none for the answer.",
    )
    agent_id: UUID | None = Field(
        default=None,
        description="One of the project's agents: the model answers with that agent's system "
        "prompt. Omitted: no system prompt.",
    )


class AskResponse(BaseModel):
    """The model's answer, and which gateway model gave it."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"output": "pong", "model_alias": "local-coder"}]}
    )

    output: str = Field(description="The model's answer.")
    model_alias: str = Field(description="Gateway alias of the model that answered.")


@lru_cache
def get_model() -> Model:
    return build_model(load_config(os.environ.get("ASF_CONFIG_PATH", "config/asf.yaml")))


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Fail on missing gateway or bad sandbox settings at startup, so the runtime never reports
    # healthy without them.
    get_model()
    sandboxes.get_sandboxes()
    yield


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
    description="Sends one prompt to the project's default model and returns its answer. "
    "Temporary, for testing model access until agents can chat.",
    responses={
        200: {"description": "The model answered."},
        404: {"description": "The project has no agent with this `agent_id`."},
        502: {
            "description": "The gateway rejected the request (bad key, unknown model), or the "
            "model gave no usable answer (e.g. `max_tokens` used up)."
        },
        503: {"description": "Model unreachable, overloaded or rate-limited; retry later."},
    },
)
async def ask_model(body: AskRequest, model: Annotated[Model, Depends(get_model)]) -> AskResponse:
    system_prompt: list[str] = []
    if body.agent_id is not None:
        agent = next((a for a in agents.read_agents() if a.id == body.agent_id), None)
        if agent is None:
            raise HTTPException(404, "The project has no agent with this id.")
        system_prompt.append(agent.system_prompt)
    try:
        result = await Agent(model, system_prompt=system_prompt).run(
            body.prompt, model_settings={"max_tokens": body.max_tokens}
        )
    except OutputTokenLimitExceeded as exc:
        raise HTTPException(502, "The model used all max_tokens before answering.") from exc
    except UnexpectedModelBehavior as exc:
        raise HTTPException(502, "The model returned no usable answer.") from exc
    except ModelAPIError as exc:
        # Fields only: gateway error bodies can echo the prompt.
        log.warning("model_request_failed", log_id="c41e9d", error_type=type(exc).__name__)
        if isinstance(exc, TEMPORARY_ERRORS):
            raise HTTPException(503, "Model unavailable. Try again later.") from exc
        raise HTTPException(502, "The gateway rejected the request.") from exc
    return AskResponse(output=result.output, model_alias=model.model_name)


public.include_router(agents.router)
public.include_router(sandboxes.router)


async def handle_internal_error(_request: Request, _exc: Exception) -> ProblemResponse:
    return ProblemResponse(500, detail="Internal error.")


def create_app() -> FastAPI:
    app = FastAPI(
        title="ASF Project Runtime",
        description="A project's own API, reached through the control plane.",
        # Operation ids are handler names (`ask_model`), so generated clients get stable names.
        generate_unique_id_function=lambda route: route.name,
        lifespan=lifespan,
    )
    fastapi_problem_details.init_app(app)
    # After init_app: replaces its catch-all, which returns the exception's text.
    app.add_exception_handler(Exception, handle_internal_error)
    app.include_router(public)
    return app
