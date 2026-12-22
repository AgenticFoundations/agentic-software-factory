from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from asf_contracts.capabilities import CapabilityName
from asf_contracts.policies import PolicyName
from asf_contracts.skills import SkillName
from asf_contracts.tools import ToolName


class ToolOverride(BaseModel):
    """How a definition renames one of its tools or rewrites what it's for."""

    model_config = ConfigDict(frozen=True)

    name: str | None = Field(
        default=None,
        pattern=r"^[A-Za-z0-9_-]{1,64}$",
        description="The name the model calls the tool under, in place of the tool's own.",
        examples=["current_time"],
    )
    description: str | None = Field(
        default=None,
        min_length=1,
        description="What the tool is for, in place of the tool's own description.",
        examples=["Today's date and time in UTC."],
    )


class PublishedAgent(BaseModel):
    """One of a project's agents, with the definition it was added from."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    agent_key: str
    name: str
    system_prompt: str
    tools: tuple[ToolName, ...]
    tool_overrides: Mapping[ToolName, ToolOverride] = Field(default_factory=dict)
    capabilities: tuple[CapabilityName, ...]
    skills: tuple[SkillName, ...]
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


EXTENSIBLE = ("permission_policy", "tools", "tool_overrides", "capabilities", "skills")
NOT_YAML = "The agent definitions are not valid YAML."
NOT_A_LIST = "The agent definitions are not a list."


def load_agents(text: str) -> tuple[list[PublishedAgent], list[RefusedAgent]]:
    """The agents `text` defines and those this harness can't serve.

    Raises `ValueError` or `TypeError` when `text` isn't readable as agent definitions.
    """
    try:
        items = yaml.safe_load(text) or []
    except yaml.YAMLError as exc:
        raise ValueError(NOT_YAML) from exc
    if not isinstance(items, list):
        raise TypeError(NOT_A_LIST)
    agents: list[PublishedAgent] = []
    refused: list[RefusedAgent] = []
    for item in items:
        try:
            agents.append(PublishedAgent.model_validate(item))
        except ValidationError as exc:
            # A newer control plane may publish a policy, tool, capability or skill this harness
            # doesn't know; it can't honour that, so it refuses only that agent.
            errors = exc.errors()
            if not all(
                error["type"] == "literal_error" and error["loc"][0] in EXTENSIBLE
                for error in errors
            ):
                raise
            unknown = tuple(str(error["input"]) for error in errors)
            refused.append(RefusedAgent(id=item["id"], unknown=unknown))
    return agents, refused
