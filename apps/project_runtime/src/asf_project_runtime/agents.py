import os
from pathlib import Path
from uuid import UUID

from asf_contracts.agents import load_agents as load_published
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field


class Agent(BaseModel):
    """An agent added to the project."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f",
                    "key": "chat",
                    "name": "chat-1",
                    "system_prompt": "You are a helpful assistant for a software project.",
                    "tools": [],
                    "capabilities": ["chat"],
                }
            ]
        }
    )

    id: UUID = Field(description="The agent's id in the project.")
    key: str = Field(description="Key of the agent definition it is an instance of.")
    name: str = Field(description="Name unique within the project.")
    system_prompt: str = Field(description="Instructions the agent starts every task with.")
    tools: list[str] = Field(description="Names of the tools the agent may call.")
    capabilities: list[str] = Field(
        description="How users interact with it. `chat`: direct messages."
    )


class AgentList(BaseModel):
    """The agents the runtime serves."""

    items: list[Agent] = Field(description="Agents ordered by name.")


def load_agents() -> list[Agent]:
    # Read on every call: the file changes in place when agents are added or removed. Unset
    # where one runtime serves every project (`make dev`), which then has no agents.
    path = os.environ.get("ASF_AGENTS_PATH")
    if not path:
        return []
    return [
        Agent.model_validate(a, from_attributes=True)
        for a in load_published(Path(path).read_text())
    ]


router = APIRouter(prefix="/public", tags=["public"])


@router.get(
    "/agents",
    summary="List the project's agents",
    description=(
        "The agents added to the project, ordered by name. An agent added or removed shows "
        "here within about a minute."
    ),
    responses={200: {"description": "The project's agents."}},
)
async def list_agents() -> AgentList:
    return AgentList(items=load_agents())
