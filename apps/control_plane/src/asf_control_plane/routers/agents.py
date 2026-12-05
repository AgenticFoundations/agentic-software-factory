from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, status

from asf_control_plane.routers.params import PageParams, ProjectIdPath
from asf_control_plane.routers.responses import CREATED, NOT_IMPLEMENTED, errors
from asf_control_plane.schemas.agents import (
    AgentDefinition,
    AgentDefinitionList,
    ProjectAgent,
    ProjectAgentCreate,
    ProjectAgentList,
)
from asf_control_plane.schemas.common import EXAMPLE_AGENT_ID

router = APIRouter(tags=["agents"], responses=NOT_IMPLEMENTED)

AgentKeyPath = Annotated[str, Path(description="Key of the agent definition.", examples=["coder"])]
AgentIdPath = Annotated[UUID, Path(description="Project agent id.", examples=[EXAMPLE_AGENT_ID])]
AGENT_NOT_FOUND = "Project or agent not found."


@router.get(
    "/agents",
    summary="List agent definitions",
    description="Agent kinds a project can use, ordered by key.",
    responses={200: {"description": "A page of agent definitions."}},
)
def list_agent_definitions(page: PageParams) -> AgentDefinitionList:
    raise NotImplementedError


@router.get(
    "/agents/{agent_key}",
    summary="Get an agent definition",
    description="One agent definition: instructions, tools and capabilities.",
    responses={
        200: {"description": "The agent definition."},
        **errors({404: "No agent definition has this key."}),
    },
)
def get_agent_definition(agent_key: AgentKeyPath) -> AgentDefinition:
    raise NotImplementedError


@router.post(
    "/projects/{project_id}/agents",
    status_code=status.HTTP_201_CREATED,
    summary="Add an agent to a project",
    description=(
        "Adds an instance of an agent definition. It gets its own sandbox while the project "
        "has fewer than `max_sandboxes`; otherwise it shares one, assigned round-robin."
    ),
    responses={
        201: CREATED,
        **errors(
            {
                404: "Project or agent definition not found.",
                409: "The project is deleted, or the name is taken in this project.",
            }
        ),
    },
)
def add_project_agent(project_id: ProjectIdPath, body: ProjectAgentCreate) -> ProjectAgent:
    raise NotImplementedError


@router.get(
    "/projects/{project_id}/agents",
    summary="List a project's agents",
    description="The project's agents, each with its sandbox and status.",
    responses={200: {"description": "A page of agents."}, **errors({404: "Project not found."})},
)
def list_project_agents(project_id: ProjectIdPath, page: PageParams) -> ProjectAgentList:
    raise NotImplementedError


@router.get(
    "/projects/{project_id}/agents/{agent_id}",
    summary="Get a project's agent",
    description="One of the project's agents, with its sandbox and status.",
    responses={200: {"description": "The agent."}, **errors({404: AGENT_NOT_FOUND})},
)
def get_project_agent(project_id: ProjectIdPath, agent_id: AgentIdPath) -> ProjectAgent:
    raise NotImplementedError


@router.delete(
    "/projects/{project_id}/agents/{agent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove an agent from a project",
    description="Stops and removes the agent. A sandbox left without agents is deleted.",
    responses={204: {"description": "Agent removed."}, **errors({404: AGENT_NOT_FOUND})},
)
def remove_project_agent(project_id: ProjectIdPath, agent_id: AgentIdPath) -> None:
    raise NotImplementedError
