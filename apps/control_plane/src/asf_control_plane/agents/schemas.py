from datetime import datetime
from uuid import UUID

from asf_contracts.policies import POLICIES, PolicyName
from pydantic import BaseModel, ConfigDict, Field

from asf_control_plane.common import (
    EXAMPLE_AGENT_ID,
    EXAMPLE_PROJECT_ID,
    EXAMPLE_TIME,
    Page,
    RequestModel,
    example,
)

# Same shape as project slugs: safe in URLs, and short enough for `<key>-<n>` default names.
KEY_PATTERN = r"^[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?$"
KEY_FORMAT = (
    "Lowercase letters, digits and dashes, 1-40 characters, starting and ending alphanumeric."
)
# Control characters don't survive the published config intact (U+0085 becomes a space), and
# invisible or direction-changing characters would let one name pass for another.
NAME_PATTERN = r"^[^\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]*$"

EXAMPLE_DEFINITION = {
    "key": "coder",
    "name": "Coder",
    "description": "Writes and fixes code, and runs the tests.",
    "system_prompt": "You are a careful software engineer…",
    "permission_policy": POLICIES[0].name,
    "tools": [],
    "capabilities": ["chat"],
}


class AgentDefinition(BaseModel):
    """A kind of agent that projects can use."""

    model_config = example(EXAMPLE_DEFINITION)

    key: str = Field(
        pattern=KEY_PATTERN,
        description=f"Stable identifier; used to add the agent to a project. {KEY_FORMAT}",
    )
    name: str = Field(description="Human-readable name.")
    description: str = Field(description="What the agent is for.")
    system_prompt: str = Field(description="Instructions the agent starts every task with.")
    permission_policy: PolicyName
    tools: list[str] = Field(description="Names of the tools the agent may call.")
    capabilities: list[str] = Field(
        description="How users interact with it. `chat`: direct messages."
    )


class DefinitionFile(AgentDefinition):
    # A typo in a file must fail at startup instead of silently dropping the field.
    model_config = ConfigDict(extra="forbid")

    # No tool exists yet; a definition that names one is refused at startup.
    tools: list[str] = Field(max_length=0)


class AgentDefinitionList(BaseModel):
    """Every agent definition."""

    model_config = example({"items": [EXAMPLE_DEFINITION]})

    items: list[AgentDefinition] = Field(description="Agent definitions ordered by key.")


class ProjectAgentCreate(RequestModel):
    """An agent to add to a project."""

    model_config = example({"agent_key": "greeting"})

    agent_key: str = Field(
        pattern=KEY_PATTERN,
        description=f"Key of the agent definition to instantiate. {KEY_FORMAT}",
    )
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=60,
        pattern=NAME_PATTERN,
        description="Unique within the project; defaults to `<agent_key>-<n>`. No control or "
        "invisible formatting characters.",
    )


class ProjectAgent(BaseModel):
    """An instance of an agent definition in a project."""

    model_config = example(
        {
            "id": EXAMPLE_AGENT_ID,
            "project_id": EXAMPLE_PROJECT_ID,
            "agent_key": "greeting",
            "name": "greeting-1",
            "created_at": EXAMPLE_TIME,
        }
    )

    id: UUID = Field(description="Unique id, assigned by the server.")
    project_id: UUID = Field(description="Id of the project the agent belongs to.")
    agent_key: str = Field(description="Key of the agent definition it instantiates.")
    name: str = Field(description="Name unique within the project.")
    created_at: datetime = Field(description="When it was added (UTC).")


class ProjectAgentList(Page):
    """A paginated collection of a project's agents."""

    items: list[ProjectAgent] = Field(description="Agents ordered by name.")
