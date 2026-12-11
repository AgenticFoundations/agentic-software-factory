from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, Request, Response, status

from asf_control_plane.agents import service
from asf_control_plane.agents.entities import ProjectAgentRecord
from asf_control_plane.agents.errors import AgentNameTakenError
from asf_control_plane.agents.schemas import (
    AgentDefinition,
    AgentDefinitionList,
    ProjectAgent,
    ProjectAgentCreate,
    ProjectAgentList,
)
from asf_control_plane.common import EXAMPLE_AGENT_ID
from asf_control_plane.dependencies import SessionDep
from asf_control_plane.pagination import InvalidCursorError
from asf_control_plane.params import PageParams, ProjectIdPath
from asf_control_plane.projects.errors import ProjectDeletedError, ProjectNotFoundError
from asf_control_plane.responses import VALIDATION_ERROR_RESPONSE, created_response, error_responses

router = APIRouter(tags=["agents"])

AgentKeyPath = Annotated[
    str, Path(description="Agent definition key, as listed by the catalog.", examples=["greeting"])
]
AgentIdPath = Annotated[
    UUID,
    Path(
        description="Id assigned when the agent was added to the project.",
        examples=[EXAMPLE_AGENT_ID],
    ),
]
AGENT_NOT_FOUND = "Project not found, or it has no agent with this id."
# Deleted projects keep their agents, so restoring a project brings them back; they can be read
# but not changed.
DELETED_PROJECT = f"{ProjectDeletedError.detail} Its agents can be read but not changed."


def to_agent(record: ProjectAgentRecord) -> ProjectAgent:
    return ProjectAgent.model_validate(record, from_attributes=True)


@router.get(
    "/agents",
    summary="List agent definitions",
    description="Every kind of agent a project can use, ordered by key.",
    responses={200: {"description": "All agent definitions."}},
)
def list_agent_definitions() -> AgentDefinitionList:
    return AgentDefinitionList(items=service.list_definitions())


@router.get(
    "/agents/{agent_key}",
    summary="Get an agent definition",
    description="One kind of agent: what it is for, its instructions, tools and capabilities.",
    responses={
        200: {"description": "The agent definition."},
        **error_responses(
            {404: "No agent definition has this key.", 422: VALIDATION_ERROR_RESPONSE}
        ),
    },
)
def get_agent_definition(agent_key: AgentKeyPath) -> AgentDefinition:
    return service.get_definition(agent_key)


@router.post(
    "/projects/{project_id}/agents",
    status_code=status.HTTP_201_CREATED,
    summary="Add an agent to a project",
    description=(
        "Adds an instance of an agent definition to the project, in any state but `deleting` "
        "and `deleted`. The project's runtime lists it within about a minute."
    ),
    responses={
        201: created_response("The new agent."),
        **error_responses(
            {
                404: "Project or agent definition not found.",
                409: f"{DELETED_PROJECT} Or: {AgentNameTakenError.detail}",
                422: VALIDATION_ERROR_RESPONSE,
            }
        ),
    },
)
def add_project_agent(
    project_id: ProjectIdPath,
    body: ProjectAgentCreate,
    session: SessionDep,
    request: Request,
    response: Response,
) -> ProjectAgent:
    record = service.add_agent(session, project_id, body)
    response.headers["Location"] = request.app.url_path_for(
        "get_project_agent", project_id=project_id, agent_id=record.id
    )
    return to_agent(record)


@router.get(
    "/projects/{project_id}/agents",
    summary="List a project's agents",
    description="The project's agents, ordered by name. Deleted projects keep theirs.",
    responses={
        200: {"description": "A page of agents."},
        **error_responses(
            {
                400: InvalidCursorError.detail,
                404: ProjectNotFoundError.detail,
                422: VALIDATION_ERROR_RESPONSE,
            }
        ),
    },
)
def list_project_agents(
    project_id: ProjectIdPath, page: PageParams, session: SessionDep
) -> ProjectAgentList:
    records, next_cursor = service.list_agents(session, project_id, page.limit, page.cursor)
    return ProjectAgentList(items=[to_agent(r) for r in records], next_cursor=next_cursor)


@router.get(
    "/projects/{project_id}/agents/{agent_id}",
    summary="Get a project's agent",
    description="One of the project's agents.",
    responses={
        200: {"description": "The agent."},
        **error_responses({404: AGENT_NOT_FOUND, 422: VALIDATION_ERROR_RESPONSE}),
    },
)
def get_project_agent(
    project_id: ProjectIdPath, agent_id: AgentIdPath, session: SessionDep
) -> ProjectAgent:
    return to_agent(service.get_agent(session, project_id, agent_id))


@router.delete(
    "/projects/{project_id}/agents/{agent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove an agent from a project",
    description=(
        "Removes the agent for good. The project's runtime stops listing it within about a minute."
    ),
    responses={
        204: {"description": "Agent removed."},
        **error_responses(
            {404: AGENT_NOT_FOUND, 409: DELETED_PROJECT, 422: VALIDATION_ERROR_RESPONSE}
        ),
    },
)
def remove_project_agent(
    project_id: ProjectIdPath, agent_id: AgentIdPath, session: SessionDep
) -> None:
    service.remove_agent(session, project_id, agent_id)
