from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic_ai import Agent
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelRateLimitError,
    ModelRequestTimeout,
    ModelServerError,
    ModelUnavailableError,
    OutputTokenLimitExceeded,
    UnexpectedModelBehavior,
)

from asf_control_plane.dependencies import RoleModelFactory, get_role_model_factory
from asf_control_plane.llm.schemas import PingRequest, PingResponse
from asf_control_plane.responses import error_response

log = structlog.stdlib.get_logger(__name__)
router = APIRouter(tags=["llm"])

# Temporary failures -> 503 (retry later); others -> 502 (refused). Categories are pydantic-ai's:
# an exhausted quota is a 429 but not temporary.
TEMPORARY_ERRORS = (
    ModelConnectionError,
    ModelUnavailableError,
    ModelRateLimitError,
    ModelServerError,
    ModelRequestTimeout,
)


@router.post(
    "/ping-model",
    summary="Send a test message to a model",
    description=(
        "Sends one prompt to the model for `role` and returns its answer and token usage. "
        "Checks that the gateway is reachable."
    ),
    responses={
        200: {"description": "The model answered."},
        502: error_response(
            502,
            "Gateway rejected the request (bad key, unknown alias, prompt too long), or the "
            "model gave no usable answer (e.g. `max_tokens` used up).",
            "The gateway rejected the request.",
        ),
        503: error_response(
            503,
            "Model unreachable, overloaded or rate-limited; retry later.",
            "Model unavailable. Try again later.",
        ),
    },
)
async def ping_model(
    body: PingRequest,
    role_model_factory: Annotated[RoleModelFactory, Depends(get_role_model_factory)],
) -> PingResponse:
    model = role_model_factory(body.role)
    try:
        result = await Agent(model).run(body.prompt, model_settings={"max_tokens": body.max_tokens})
    except OutputTokenLimitExceeded as exc:
        raise HTTPException(
            502, "The model used all max_tokens before answering. Raise max_tokens."
        ) from exc
    except UnexpectedModelBehavior as exc:
        log.warning("model_answer_unusable", log_id="8b52d0", exc_info=exc)
        raise HTTPException(502, "The model returned no usable answer.") from exc
    except ModelAPIError as exc:
        # Upstream details stay in logs, never in the response.
        log.warning("model_request_failed", log_id="6f0ec6", exc_info=exc)
        if isinstance(exc, TEMPORARY_ERRORS):
            raise HTTPException(503, "Model unavailable. Try again later.") from exc
        raise HTTPException(502, "The gateway rejected the request.") from exc
    return PingResponse(
        output=result.output,
        model_alias=model.model_name,
        finish_reason=result.response.finish_reason,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
    )
