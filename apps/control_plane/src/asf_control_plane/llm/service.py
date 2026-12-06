import structlog
from pydantic_ai import Agent
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelHTTPError,
    ModelRateLimitError,
    ModelRequestTimeout,
    ModelServerError,
    ModelUnavailableError,
    OutputTokenLimitExceeded,
    UnexpectedModelBehavior,
)
from pydantic_ai.models import Model

from asf_control_plane.llm.errors import (
    GatewayRejectedError,
    MaxTokensReachedError,
    ModelAnswerUnusableError,
    ModelTemporarilyUnavailableError,
)
from asf_control_plane.llm.schemas import PingRequest, PingResponse

log = structlog.stdlib.get_logger(__name__)

# Temporary failures -> 503 (retry later); others -> 502 (refused). Categories are pydantic-ai's:
# an exhausted quota is a 429 but not temporary.
TEMPORARY_ERRORS = (
    ModelConnectionError,
    ModelUnavailableError,
    ModelRateLimitError,
    ModelServerError,
    ModelRequestTimeout,
)


async def ping_model(model: Model, request: PingRequest) -> PingResponse:
    try:
        result = await Agent(model).run(
            request.prompt, model_settings={"max_tokens": request.max_tokens}
        )
    except OutputTokenLimitExceeded as exc:
        raise MaxTokensReachedError from exc
    except UnexpectedModelBehavior as exc:
        log.warning("model_answer_unusable", log_id="8b52d0", error_type=type(exc).__name__)
        raise ModelAnswerUnusableError from exc
    except ModelAPIError as exc:
        # No exception: gateway error bodies can echo the prompt.
        log.warning(
            "model_request_failed",
            log_id="6f0ec6",
            error_type=type(exc).__name__,
            model_name=exc.model_name,
            status_code=exc.status_code if isinstance(exc, ModelHTTPError) else None,
            provider_error_code=exc.provider_error_code,
        )
        if isinstance(exc, TEMPORARY_ERRORS):
            raise ModelTemporarilyUnavailableError from exc
        raise GatewayRejectedError from exc
    return PingResponse(
        output=result.output,
        model_alias=model.model_name,
        finish_reason=result.response.finish_reason,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
    )
