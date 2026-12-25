from collections.abc import Iterator
from contextlib import contextmanager

import structlog
from asf_http.problems import ServiceError
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelContextWindowExceededError,
    ModelEmptyResponseError,
    ModelHTTPError,
    ModelRateLimitError,
    ModelRequestTimeout,
    ModelServerError,
    ModelUnavailableError,
    OutputTokenLimitExceeded,
    UnexpectedModelBehavior,
)

log = structlog.stdlib.get_logger(__name__)

# Failures worth retrying later; every other model API error is a refusal. The categories are
# pydantic-ai's: an exhausted quota is a 429 but not temporary.
TEMPORARY_ERRORS = (
    ModelConnectionError,
    ModelUnavailableError,
    ModelRateLimitError,
    ModelServerError,
    ModelRequestTimeout,
)


class MaxTokensReachedError(ServiceError):
    detail = "The model used all max_tokens before answering. Raise max_tokens."


class ModelAnswerUnusableError(ServiceError):
    detail = "The model returned no usable answer."


class GatewayRejectedError(ServiceError):
    detail = (
        "The gateway refused the request, for example for a bad key, an unknown model alias or "
        "an exhausted quota."
    )


class PromptTooLongError(ServiceError):
    detail = "The prompt is longer than the model's context window."


class ModelTemporarilyUnavailableError(ServiceError):
    detail = (
        "The model is unreachable, overloaded or rate-limited, or sent an empty answer. Try again "
        "later."
    )


@contextmanager
def translate_model_errors() -> Iterator[None]:
    try:
        yield
    except OutputTokenLimitExceeded as exc:
        raise MaxTokensReachedError from exc
    # Before the model's own failures: an empty response is the provider's.
    except ModelEmptyResponseError as exc:
        log.warning("model_answer_empty", log_id="2e7a94", model_name=exc.model_name)
        raise ModelTemporarilyUnavailableError from exc
    except UnexpectedModelBehavior as exc:
        log.warning("model_answer_unusable", log_id="8b52d0", error_type=type(exc).__name__)
        raise ModelAnswerUnusableError from exc
    except ModelAPIError as exc:
        # Fields only, not the exception: gateway error bodies can echo the prompt.
        log.warning(
            "model_request_failed",
            log_id="6f0ec6",
            error_type=type(exc).__name__,
            model_name=exc.model_name,
            status_code=exc.status_code if isinstance(exc, ModelHTTPError) else None,
            provider_error_code=exc.provider_error_code,
        )
        if isinstance(exc, ModelContextWindowExceededError):
            raise PromptTooLongError from exc
        if isinstance(exc, TEMPORARY_ERRORS):
            raise ModelTemporarilyUnavailableError from exc
        raise GatewayRejectedError from exc
