import os
from pathlib import Path
from uuid import UUID

from asf_contracts.agents import load_agents
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

EXAMPLE_AGENT = {
    "id": "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f",
    "agent_key": "greeting",
    "name": "greeting-1",
    "system_prompt": "You are the greeting agent of a software project.",
    "tools": [],
    "capabilities": ["chat"],
}


class ProjectAgent(BaseModel):
    """An agent added to the project."""

    model_config = ConfigDict(json_schema_extra={"examples": [EXAMPLE_AGENT]})

    id: UUID = Field(description="The agent's id in the project.")
    agent_key: str = Field(description="Key of the agent definition it is an instance of.")
    name: str = Field(description="Name unique within the project.")
    system_prompt: str = Field(description="Instructions the agent starts every task with.")
    tools: list[str] = Field(description="Names of the tools the agent may call.")
    capabilities: list[str] = Field(
        description="How users interact with it. `chat`: direct messages."
    )


class ProjectAgentList(BaseModel):
    """The agents the runtime serves."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"items": [EXAMPLE_AGENT]}]})

    items: list[ProjectAgent] = Field(description="Agents ordered by name.")


def read_agents() -> list[ProjectAgent]:
    # Read on every call: the file changes in place when agents are added or removed. Unset when
    # the runtime runs outside a project (locally), which then has no agents.
    path = os.environ.get("ASF_AGENTS_PATH")
    if not path:
        return []
    return [
        ProjectAgent.model_validate(a, from_attributes=True)
        for a in load_agents(Path(path).read_text())
    ]


router = APIRouter()


@router.get(
    "/agents",
    summary="List the project's agents",
    description=(
        "The agents added to the project, ordered by name. An agent added or removed shows "
        "here within about a minute."
    ),
    responses={200: {"description": "The project's agents."}},
)
def list_agents() -> ProjectAgentList:
    return ProjectAgentList(items=read_agents())
