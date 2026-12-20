from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

AgentId = Annotated[UUID, Field(examples=["5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f"])]


class HealthResponse(BaseModel):
    """A passing health check."""

    status: Literal["ok"] = Field(
        description="`ok`: the runtime is serving requests.", examples=["ok"]
    )


class ProjectAgent(BaseModel):
    """An agent added to the project."""

    id: AgentId = Field(description="The agent's id in the project.")
    agent_key: str = Field(
        description="Key of the agent definition it is an instance of.", examples=["greeting"]
    )
    name: str = Field(description="Name unique within the project.", examples=["greeting-1"])
    system_prompt: str = Field(
        description="Instructions the agent starts every task with.",
        examples=["You are the greeting agent of a software project."],
    )
    tools: list[str] = Field(
        description="Names of the tools the agent may call.",
        examples=[["read_file", "write_file", "shell"]],
    )
    capabilities: list[str] = Field(
        description="How users interact with it. `chat`: direct messages.", examples=[["chat"]]
    )


class ProjectAgentList(BaseModel):
    """The agents the runtime serves."""

    items: list[ProjectAgent] = Field(description="Agents ordered by name.")
