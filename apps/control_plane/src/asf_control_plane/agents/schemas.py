from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from asf_control_plane.common import (
    EXAMPLE_AGENT_ID,
    EXAMPLE_PROJECT_ID,
    EXAMPLE_SANDBOX_NAME,
    Page,
    RequestModel,
    example,
)

AgentStatus = Literal["idle", "working", "stopped"]


class AgentDefinition(BaseModel):
    """A kind of agent that projects can use."""

    model_config = example(
        {
            "key": "coder",
            "name": "Coder",
            "description": "Writes and fixes code, and runs the tests.",
            "system_prompt": "You are a careful software engineer…",
            "tools": ["run_command", "read_file", "write_file", "list_files"],
            "capabilities": ["chat"],
        }
    )

    key: str = Field(description="Stable identifier; used to add the agent to a project.")
    name: str = Field(description="Human-readable name.")
    description: str = Field(description="What the agent is for.")
    system_prompt: str = Field(description="Instructions the agent starts every task with.")
    tools: list[str] = Field(description="Tools the agent may call in its sandbox.")
    capabilities: list[str] = Field(
        description="How users interact with it. `chat`: direct messages."
    )


class AgentDefinitionList(Page):
    """A paginated collection of agent definitions."""

    items: list[AgentDefinition] = Field(description="Agent definitions ordered by key.")


class ProjectAgentCreate(RequestModel):
    """An agent to add to a project."""

    model_config = example({"agent_key": "coder"})

    agent_key: str = Field(description="Key of the agent definition to instantiate.")
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=60,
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
            "sandbox_name": EXAMPLE_SANDBOX_NAME,
            "status": "idle",
        }
    )

    id: UUID = Field(description="Unique id, assigned by the server.")
    project_id: UUID = Field(description="Id of the project the agent belongs to.")
    agent_key: str = Field(description="Key of the agent definition it instantiates.")
    name: str = Field(description="Name unique within the project.")
    sandbox_name: str | None = Field(
        description="Sandbox where it runs commands, possibly shared; `null` while the "
        "project is stopped."
    )
    status: AgentStatus = Field(
        description="`idle`: waiting. `working`: running a task. `stopped`: halted with the "
        "project."
    )


class ProjectAgentList(Page):
    """A paginated collection of a project's agents."""

    items: list[ProjectAgent] = Field(description="Agents ordered by name.")
