from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from asf_control_plane.common import (
    EXAMPLE_AGENT_ID,
    EXAMPLE_PROJECT_ID,
    EXAMPLE_TIME,
    Page,
    RequestModel,
    example,
)

EXAMPLE_DEFINITION = {
    "key": "coder",
    "name": "Coder",
    "description": "Writes and fixes code, and runs the tests.",
    "system_prompt": "You are a careful software engineer…",
    "tools": ["run_command", "read_file", "write_file", "list_files"],
    "capabilities": ["chat"],
}


class AgentDefinition(BaseModel):
    """A kind of agent that projects can use."""

    model_config = example(EXAMPLE_DEFINITION)

    key: str = Field(description="Stable identifier; used to add the agent to a project.")
    name: str = Field(description="Human-readable name.")
    description: str = Field(description="What the agent is for.")
    system_prompt: str = Field(description="Instructions the agent starts every task with.")
    tools: list[str] = Field(description="Names of the tools the agent may call.")
    capabilities: list[str] = Field(
        description="How users interact with it. `chat`: direct messages."
    )


class AgentDefinitionList(BaseModel):
    """Every agent definition."""

    model_config = example({"items": [EXAMPLE_DEFINITION]})

    items: list[AgentDefinition] = Field(description="Agent definitions ordered by key.")


class ProjectAgentCreate(RequestModel):
    """An agent to add to a project."""

    model_config = example({"agent_key": "coder"})

    agent_key: str = Field(description="Key of the agent definition to instantiate.")
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=60,
        pattern=r"^[^\x00]*$",
        description="Unique within the project; defaults to `<agent_key>-<n>`.",
    )


class ProjectAgent(BaseModel):
    """An instance of an agent definition in a project."""

    model_config = example(
        {
            "id": EXAMPLE_AGENT_ID,
            "project_id": EXAMPLE_PROJECT_ID,
            "agent_key": "coder",
            "name": "coder-1",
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
