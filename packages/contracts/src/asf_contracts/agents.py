from collections.abc import Sequence
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, TypeAdapter

from asf_contracts.policies import PolicyName


class PublishedAgent(BaseModel):
    """One of a project's agents, with the definition it was added from."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    agent_key: str
    name: str
    system_prompt: str
    tools: tuple[str, ...]
    capabilities: tuple[str, ...]
    permission_policy: PolicyName


PUBLISHED_AGENTS = TypeAdapter(list[PublishedAgent])


def dump_agents(agents: Sequence[PublishedAgent]) -> str:
    # Keep the YAML ASCII-only. The control plane places it in a ConfigMap that the
    # Kubernetes client applies; a request body carrying non-ASCII characters would be
    # JSON-encoded (with surrogate escapes for astral code points) and the API server's
    # YAML parser rejects those. ASCII-only output round-trips through the same pipeline.
    dumped = [agent.model_dump(mode="json") for agent in agents]
    return yaml.safe_dump(dumped, sort_keys=False)


def load_agents(text: str) -> list[PublishedAgent]:
    return PUBLISHED_AGENTS.validate_python(yaml.safe_load(text) or [])
