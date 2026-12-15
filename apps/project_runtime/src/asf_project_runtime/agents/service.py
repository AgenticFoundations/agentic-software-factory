from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import structlog
from asf_contracts.agents import PublishedAgent, load_agents
from asf_model_client import TEMPORARY_ERRORS, build_model, load_config
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelAPIError, OutputTokenLimitExceeded, UnexpectedModelBehavior
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings

from asf_project_runtime.settings import Settings

log = structlog.stdlib.get_logger(__name__)


def read_agents() -> list[PublishedAgent]:
    # Read on every call: the file changes in place when agents are added or removed. Unset when
    # the runtime runs outside a project (locally), which then has no agents.
    path = Settings().agents_path
    if not path:
        return []
    return load_agents(Path(path).read_text())


@lru_cache
def get_model() -> Model:
    return build_model(load_config(Settings().config_path))


class ModelError(Exception):
    """Base for the ways a model request can fail."""


class ModelGatewayRejectedError(ModelError):
    """The gateway rejected the request."""

    def __init__(self) -> None:
        super().__init__("The gateway rejected the request.")


class ModelMaxTokensUsedUpError(ModelError):
    """The model used all max_tokens before answering."""

    def __init__(self) -> None:
        super().__init__("The model used all max_tokens before answering.")


class ModelNoAnswerError(ModelError):
    """The model returned no usable answer."""

    def __init__(self) -> None:
        super().__init__("The model returned no usable answer.")


class ModelUnreachableError(ModelError):
    """The model is unreachable, overloaded or rate-limited."""

    def __init__(self) -> None:
        super().__init__("Model unavailable. Try again later.")


async def run_prompt(
    model: Model,
    prompt: str,
    *,
    system_prompt: Sequence[str] = (),
    max_tokens: int | None = None,
) -> str:
    model_settings: ModelSettings = {}
    if max_tokens is not None:
        model_settings["max_tokens"] = max_tokens
    try:
        result = await Agent(model, system_prompt=system_prompt).run(
            prompt, model_settings=model_settings
        )
    except OutputTokenLimitExceeded as exc:
        raise ModelMaxTokensUsedUpError from exc
    except UnexpectedModelBehavior as exc:
        raise ModelNoAnswerError from exc
    except ModelAPIError as exc:
        # Fields only: gateway error bodies can echo the prompt.
        log.warning("model_request_failed", log_id="c41e9d", error_type=type(exc).__name__)
        if isinstance(exc, TEMPORARY_ERRORS):
            raise ModelUnreachableError from exc
        raise ModelGatewayRejectedError from exc
    return result.output
