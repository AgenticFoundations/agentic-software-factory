from collections.abc import Sequence
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, TypeAdapter


class PublishedAgent(BaseModel):
    """One of a project's agents, with the definition it was added from."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    agent_key: str
    name: str
    system_prompt: str
    tools: tuple[str, ...]
    capabilities: tuple[str, ...]


PUBLISHED_AGENTS = TypeAdapter(list[PublishedAgent])


def dump_agents(agents: Sequence[PublishedAgent]) -> str:
    # ASCII-only on purpose: the control plane stores this in a ConfigMap through a Kubernetes
    # apply, whose request body is JSON-serialized first; characters outside the Basic
    # Multilingual Plane (emoji and the like) arrive as surrogate escapes that the API
    # server's YAML parser rejects. Escaped sequences round-trip.
    return yaml.safe_dump([agent.model_dump(mode="json") for agent in agents], sort_keys=False)


def load_agents(text: str) -> list[PublishedAgent]:
    return PUBLISHED_AGENTS.validate_python(yaml.safe_load(text) or [])
