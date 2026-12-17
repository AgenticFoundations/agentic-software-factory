from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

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
    agents, refused = load_agents(Path(path).read_text())
    for agent in refused:
        log.warning(
            "agent_refused",
            log_id="d41f8a",
            agent_id=agent.id,
            permission_policy=agent.permission_policy,
        )
    return agents


def get_model() -> Model:
    return build_model(load_config(Settings().config_path))


class ModelError(Exception):
    message = "The model request failed."

    def __init__(self) -> None:
        super().__init__(self.message)


class ModelGatewayRejectedError(ModelError):
    message = "The gateway rejected the request."


class ModelMaxTokensUsedUpError(ModelError):
    message = "The model used all max_tokens before answering."


class ModelNoAnswerError(ModelError):
    message = "The model returned no usable answer."


class ModelUnreachableError(ModelError):
    message = "Model unavailable. Try again later."


class AgentNotFoundError(ModelError):
    message = "The project has no agent with this id."


@dataclass(frozen=True)
class AskResult:
    output: str
    model_alias: str


async def run_prompt(
    model: Model,
    prompt: str,
    *,
    system_prompt: Sequence[str],
    max_tokens: int | None,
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


async def ask(
    model: Model, prompt: str, *, agent_id: UUID | None = None, max_tokens: int
) -> AskResult:
    system_prompt: Sequence[str] = []
    if agent_id is not None:
        agent = next((a for a in read_agents() if a.id == agent_id), None)
        if agent is None:
            raise AgentNotFoundError
        system_prompt = [agent.system_prompt]
    output = await run_prompt(model, prompt, system_prompt=system_prompt, max_tokens=max_tokens)
    return AskResult(output=output, model_alias=model.model_name)
