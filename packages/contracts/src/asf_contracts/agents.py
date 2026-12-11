from collections.abc import Sequence
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, TypeAdapter

# The file the control plane publishes into a project and its runtime reads.
AGENTS_FILE = "agents.yaml"


class PublishedAgent(BaseModel):
    """One of a project's agents, with the definition it was added from."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    key: str
    name: str
    system_prompt: str
    tools: tuple[str, ...]
    capabilities: tuple[str, ...]


PUBLISHED_AGENTS = TypeAdapter(list[PublishedAgent])


def dump_agents(agents: Sequence[PublishedAgent]) -> str:
    return yaml.safe_dump(
        [agent.model_dump(mode="json") for agent in agents], sort_keys=False, allow_unicode=True
    )


def load_agents(text: str) -> list[PublishedAgent]:
    return PUBLISHED_AGENTS.validate_python(yaml.safe_load(text) or [])
