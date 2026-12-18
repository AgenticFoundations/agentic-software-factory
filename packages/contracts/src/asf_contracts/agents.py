from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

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


@dataclass(frozen=True)
class RefusedAgent:
    id: str
    permission_policy: str


def dump_agents(agents: Sequence[PublishedAgent]) -> str:
    # Keep the default ASCII-only output: the Kubernetes client JSON-encodes the ConfigMap it
    # applies, astral characters become surrogate escapes, and the API server's YAML parser
    # rejects those.
    return yaml.safe_dump([agent.model_dump(mode="json") for agent in agents], sort_keys=False)


def load_agents(text: str) -> tuple[list[PublishedAgent], list[RefusedAgent]]:
    agents: list[PublishedAgent] = []
    refused: list[RefusedAgent] = []
    for item in yaml.safe_load(text) or []:
        try:
            agents.append(PublishedAgent.model_validate(item))
        except ValidationError as exc:
            # A newer control plane may publish a policy this harness doesn't know; it can't
            # enforce that policy, so it refuses only that agent.
            errors = exc.errors()
            if (
                len(errors) != 1
                or errors[0]["type"] != "literal_error"
                or errors[0]["loc"] != ("permission_policy",)
            ):
                raise
            refused.append(RefusedAgent(id=item["id"], permission_policy=item["permission_policy"]))
    return agents, refused
