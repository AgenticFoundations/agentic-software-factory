import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic_ai import Agent
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelHTTPError,
    ModelRateLimitError,
    ModelServerError,
    ModelUnavailableError,
    OutputTokenLimitExceeded,
    UnexpectedModelBehavior,
)

from asf_control_plane.dependencies import RoleModelFactory, get_role_model_factory
from asf_control_plane.routers.responses import error_response
from asf_control_plane.schemas.llm import PingRequest, PingResponse

log = logging.getLogger(__name__)
router = APIRouter(tags=["llm"])

# Temporary failures map to 503 so clients retry later; anything else means the gateway refused
# the request (502), and retrying won't help.
TEMPORARY_ERRORS = (
    ModelConnectionError,
    ModelUnavailableError,
    ModelRateLimitError,
    ModelServerError,
)


def _is_temporary(exc: ModelAPIError) -> bool:
    if isinstance(exc, TEMPORARY_ERRORS):
        return True
    status = exc.status_code if isinstance(exc, ModelHTTPError) else None
    return status is not None and (status >= 500 or status in (408, 429))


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
            "The gateway rejected the request (AuthenticationError).",
        ),
        503: error_response(
            503,
            "Model unreachable, overloaded or rate-limited; retry later.",
            "Model unavailable (ModelConnectionError). Try again later.",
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
        log.warning("Model returned no usable answer", exc_info=exc)
        raise HTTPException(502, "The model returned no usable answer.") from exc
    except ModelAPIError as exc:
        log.warning("Model request failed", exc_info=exc)  # full upstream details stay in logs
        kind = type(exc).__name__
        if _is_temporary(exc):
            raise HTTPException(503, f"Model unavailable ({kind}). Try again later.") from exc
        raise HTTPException(502, f"The gateway rejected the request ({kind}).") from exc
    return PingResponse(
        output=result.output,
        model_alias=model.model_name,
        finish_reason=result.response.finish_reason,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
    )
