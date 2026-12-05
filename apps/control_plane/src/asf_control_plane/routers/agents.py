"""Agent definitions (the catalog, defined in code) and the agents added to a project."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, status

from asf_control_plane.routers.pagination import DEFAULT_LIMIT, Cursor, Limit
from asf_control_plane.routers.stubs import ProjectIdPath, errors, not_implemented
from asf_control_plane.schemas.agents import (
    AgentDefinition,
    AgentDefinitionList,
    ProjectAgent,
    ProjectAgentCreate,
    ProjectAgentList,
)

router = APIRouter(tags=["agents"])

AgentKeyPath = Annotated[str, Path(description="Agent definition key.", examples=["coder"])]
ProjectAgentIdPath = Annotated[
    UUID,
    Path(description="Project agent id.", examples=["5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f"]),
]


@router.get(
    "/agents",
    summary="List agent definitions",
    description="The kinds of agents a project can use: prompt, tools and capabilities.",
    responses={200: {"description": "The agent definitions."}, **errors()},
)
def list_agent_definitions(
    limit: Limit = DEFAULT_LIMIT, cursor: Cursor = None
) -> AgentDefinitionList:
    not_implemented()


@router.get(
    "/agents/{agent_key}",
    summary="Get an agent definition",
    description="Returns one agent definition.",
    responses={
        200: {"description": "The agent definition."},
        **errors({404: "No agent definition has this key."}),
    },
)
def get_agent_definition(agent_key: AgentKeyPath) -> AgentDefinition:
    not_implemented()


@router.post(
    "/projects/{project_id}/agents",
    status_code=status.HTTP_201_CREATED,
    summary="Add an agent to a project",
    description=(
        "Adds an instance of an agent definition to the project and assigns it a sandbox "
        "from the pool (round-robin; agents may share a sandbox)."
    ),
    responses={
        201: {
            "description": "Agent added.",
            "headers": {
                "Location": {"description": "URL of the new agent.", "schema": {"type": "string"}}
            },
        },
        **errors(
            {
                404: "Project or agent definition not found.",
                409: "The project is deleted, or the name is taken in this project.",
            }
        ),
    },
)
def add_project_agent(project_id: ProjectIdPath, body: ProjectAgentCreate) -> ProjectAgent:
    not_implemented()


@router.get(
    "/projects/{project_id}/agents",
    summary="List a project's agents",
    description="The project's agents, their sandboxes and what they are doing.",
    responses={
        200: {"description": "The project's agents."},
        **errors({404: "Project not found."}),
    },
)
def list_project_agents(
    project_id: ProjectIdPath, limit: Limit = DEFAULT_LIMIT, cursor: Cursor = None
) -> ProjectAgentList:
    not_implemented()


@router.delete(
    "/projects/{project_id}/agents/{agent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove an agent from a project",
    description="Stops the agent and removes it from the project.",
    responses={
        204: {"description": "Agent removed."},
        **errors({404: "Project or agent not found."}),
    },
)
def remove_project_agent(project_id: ProjectIdPath, agent_id: ProjectAgentIdPath) -> None:
    not_implemented()
