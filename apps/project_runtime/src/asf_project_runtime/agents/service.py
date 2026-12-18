from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import structlog
from asf_contracts.agents import PublishedAgent, load_agents
from asf_model_client import translate_model_errors
from pydantic_ai import Agent
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings

from asf_project_runtime.agents.errors import AgentNotFoundError

log = structlog.stdlib.get_logger(__name__)


def read_agents(path: Path | None) -> list[PublishedAgent]:
    # Read on every call: the file changes in place when agents are added or removed.
    if path is None:
        return []
    agents, refused = load_agents(path.read_text(encoding="utf-8"))
    for agent in refused:
        log.warning(
            "agent_refused",
            log_id="d41f8a",
            agent_id=agent.id,
            permission_policy=agent.permission_policy,
        )
    return agents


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
    with translate_model_errors():
        result = await Agent(model, system_prompt=system_prompt).run(
            prompt, model_settings=model_settings
        )
    return result.output


async def ask(
    model: Model,
    prompt: str,
    *,
    agents_path: Path | None,
    agent_id: UUID | None = None,
    max_tokens: int,
) -> AskResult:
    system_prompt: Sequence[str] = []
    if agent_id is not None:
        agent = next((a for a in read_agents(agents_path) if a.id == agent_id), None)
        if agent is None:
            raise AgentNotFoundError
        system_prompt = [agent.system_prompt]
    output = await run_prompt(model, prompt, system_prompt=system_prompt, max_tokens=max_tokens)
    return AskResult(output=output, model_alias=model.model_name)
