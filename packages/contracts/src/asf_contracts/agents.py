from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from asf_contracts.capabilities import CapabilityName
from asf_contracts.policies import PolicyName
from asf_contracts.tools import ToolName


class ToolOverride(BaseModel):
    """How a definition renames one of its tools or rewrites what it's for."""

    model_config = ConfigDict(frozen=True)

    name: str | None = Field(
        default=None,
        min_length=1,
        description="The name the model calls the tool under, in place of the tool's own.",
        examples=["run_command"],
    )
    description: str | None = Field(
        default=None,
        description="What the tool is for, in place of the tool's own description.",
        examples=["Runs a shell command in the project's sandbox."],
    )


class PublishedAgent(BaseModel):
    """One of a project's agents, with the definition it was added from."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    agent_key: str
    name: str
    system_prompt: str
    tools: tuple[ToolName, ...]
    tool_overrides: dict[ToolName, ToolOverride] = Field(
        default_factory=dict,
        description="Per-tool name and description overrides, keyed by the tool's name.",
    )
    capabilities: tuple[CapabilityName, ...]
    permission_policy: PolicyName


@dataclass(frozen=True)
class RefusedAgent:
    id: str
    unknown: tuple[str, ...]


def dump_agents(agents: Sequence[PublishedAgent]) -> str:
    # Keep the default ASCII-only output: the Kubernetes client JSON-encodes the ConfigMap it
    # applies, astral characters become surrogate escapes, and the API server's YAML parser
    # rejects those.
    return yaml.safe_dump([agent.model_dump(mode="json") for agent in agents], sort_keys=False)


EXTENSIBLE = ("permission_policy", "tools", "tool_overrides", "capabilities")


def load_agents(text: str) -> tuple[list[PublishedAgent], list[RefusedAgent]]:
    agents: list[PublishedAgent] = []
    refused: list[RefusedAgent] = []
    for item in yaml.safe_load(text) or []:
        try:
            agents.append(PublishedAgent.model_validate(item))
        except ValidationError as exc:
            # A newer control plane may publish a policy, tool or capability this harness doesn't
            # know; it can't honour that, so it refuses only that agent.
            errors = exc.errors()
            if not all(
                error["type"] == "literal_error" and error["loc"][0] in EXTENSIBLE
                for error in errors
            ):
                raise
            unknown = tuple(str(error["input"]) for error in errors)
            refused.append(RefusedAgent(id=item["id"], unknown=unknown))
    return agents, refused
