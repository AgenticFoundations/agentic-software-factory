from pathlib import Path
from typing import Any
from uuid import UUID

import structlog
from asf_contracts.agents import PublishedAgent, load_agents
from pydantic_ai import Agent, DeferredToolRequests
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings

from asf_project_runtime.agents.errors import AgentNotFoundError
from asf_project_runtime.tools import TOOL_SECONDS, ToolRegistry

log = structlog.stdlib.get_logger(__name__)

# Bounds what each response can generate on the shared gateway.
MAX_TOKENS = 4096
# The default of one lets two malformed shell calls end the run.
TOOL_RETRIES = 3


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
            unknown=agent.unknown,
        )
    return agents


def get_agent(path: Path | None, agent_id: UUID) -> PublishedAgent:
    agent = next((a for a in read_agents(path) if a.id == agent_id), None)
    if agent is None:
        raise AgentNotFoundError
    return agent


def build_agent(model: Model, tools: ToolRegistry, agent: PublishedAgent) -> Agent[None, Any]:
    # Instructions, not a system prompt: they are sent with every request and never stored, so a
    # changed definition reaches conversations it already has.
    return Agent(
        model,
        # A client tool call ends the run with the call open; the client's answer resumes it.
        output_type=[str, DeferredToolRequests],
        instructions=agent.system_prompt,
        capabilities=tools.capabilities(agent.tools),
        toolsets=tools.toolsets(agent.tools),
        retries={"tools": TOOL_RETRIES},
        tool_timeout=TOOL_SECONDS,
        model_settings=ModelSettings(max_tokens=MAX_TOKENS),
    )
