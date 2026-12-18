from collections.abc import Sequence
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


async def ask(
    model: Model,
    prompt: str,
    *,
    agents_path: Path | None,
    agent_id: UUID | None = None,
    max_tokens: int,
) -> str:
    system_prompt: Sequence[str] = []
    if agent_id is not None:
        agent = next((a for a in read_agents(agents_path) if a.id == agent_id), None)
        if agent is None:
            raise AgentNotFoundError
        system_prompt = [agent.system_prompt]
    with translate_model_errors():
        result = await Agent(model, system_prompt=system_prompt).run(
            prompt, model_settings=ModelSettings(max_tokens=max_tokens)
        )
    return result.output
