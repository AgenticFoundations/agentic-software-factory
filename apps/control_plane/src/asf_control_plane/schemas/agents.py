from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from asf_control_plane.schemas.common import Page

AgentStatus = Literal["idle", "working", "stopped"]

AGENT_DEFINITION_EXAMPLE = {
    "key": "coder",
    "name": "Coder",
    "description": "Writes and fixes code, and runs the tests.",
    "system_prompt": "You are a careful software engineer…",
    "tools": ["run_command", "read_file", "write_file", "list_files"],
    "capabilities": ["chat"],
}
PROJECT_AGENT_EXAMPLE = {
    "id": "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f",
    "project_id": "0b7d6c1e-4a52-4d8f-9a39-1f0c2e7b9d11",
    "agent_key": "coder",
    "name": "coder-1",
    "sandbox_name": "sandbox-7xk2p",
    "status": "idle",
}


class AgentDefinition(BaseModel):
    """A kind of agent, defined in code: its prompt, tools and capabilities."""

    key: str = Field(description="Unique key.", examples=["coder"])
    name: str = Field(description="Display name.", examples=["Coder"])
    description: str = Field(
        description="What the agent does.", examples=[AGENT_DEFINITION_EXAMPLE["description"]]
    )
    system_prompt: str = Field(
        description="Instructions the agent starts with.",
        examples=[AGENT_DEFINITION_EXAMPLE["system_prompt"]],
    )
    tools: list[str] = Field(
        description="Tools the agent can call.", examples=[AGENT_DEFINITION_EXAMPLE["tools"]]
    )
    capabilities: list[str] = Field(
        description="What users can do with it. `chat`: message it directly.",
        examples=[["chat"]],
    )


class AgentDefinitionList(Page):
    """A page of agent definitions, by key."""

    items: list[AgentDefinition] = Field(
        description="The definitions.", examples=[[AGENT_DEFINITION_EXAMPLE]]
    )


class ProjectAgentCreate(BaseModel):
    """Add an agent definition to a project."""

    agent_key: str = Field(description="Agent definition key.", examples=["coder"])
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=60,
        description="Name within the project. Default: `<agent_key>-<n>`.",
        examples=["coder-1"],
    )


class ProjectAgent(BaseModel):
    """An agent working in a project (an instance of an agent definition)."""

    id: UUID = Field(description="Project agent id.", examples=[PROJECT_AGENT_EXAMPLE["id"]])
    project_id: UUID = Field(
        description="Project id.", examples=[PROJECT_AGENT_EXAMPLE["project_id"]]
    )
    agent_key: str = Field(description="Agent definition key.", examples=["coder"])
    name: str = Field(description="Name within the project.", examples=["coder-1"])
    sandbox_name: str | None = Field(
        description="Sandbox it works in; null while the project is stopped.",
        examples=["sandbox-7xk2p"],
    )
    status: AgentStatus = Field(description="What it is doing.", examples=["idle"])


class ProjectAgentList(Page):
    """A page of a project's agents."""

    items: list[ProjectAgent] = Field(description="The agents.", examples=[[PROJECT_AGENT_EXAMPLE]])
