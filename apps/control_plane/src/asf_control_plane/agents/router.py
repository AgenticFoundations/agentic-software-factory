from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, Request, Response, status

from asf_control_plane.agents import service
from asf_control_plane.agents.entities import ProjectAgentRecord
from asf_control_plane.agents.errors import (
    AgentDefinitionNotFoundError,
    AgentLimitReachedError,
    AgentNameTakenError,
    AgentsReadOnlyError,
    ProjectAgentNotFoundError,
)
from asf_control_plane.agents.schemas import (
    KEY_FORMAT,
    KEY_PATTERN,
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
from asf_control_plane.projects.errors import ProjectNotFoundError
from asf_control_plane.responses import (
    VALIDATION_ERROR_RESPONSE,
    created_response,
    error_cases,
    error_responses,
)

router = APIRouter(tags=["agents"])

AgentKeyPath = Annotated[
    str,
    Path(
        pattern=KEY_PATTERN,
        description=f"Agent definition key, as listed by the catalog. {KEY_FORMAT}",
        examples=["greeting"],
    ),
]
AgentIdPath = Annotated[
    UUID,
    Path(
        description="Id assigned when the agent was added to the project.",
        examples=[EXAMPLE_AGENT_ID],
    ),
]
AGENT_NOT_FOUND = error_cases(
    "The project or its agent doesn't exist.", ProjectNotFoundError, ProjectAgentNotFoundError
)
PUBLISHED_WITHIN = (
    "while the project's runtime is running, it reflects the change within about a minute"
)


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
    description="One kind of agent: what it is for, its instructions, its permission policy, "
    "tools and capabilities.",
    responses={
        200: {"description": "The agent definition."},
        **error_responses(
            {404: AgentDefinitionNotFoundError.detail, 422: VALIDATION_ERROR_RESPONSE}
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
        f"and `deleted`; {PUBLISHED_WITHIN}."
    ),
    responses={
        201: created_response("The new agent."),
        **error_responses(
            {
                404: error_cases(
                    "The project or the agent definition doesn't exist.",
                    ProjectNotFoundError,
                    AgentDefinitionNotFoundError,
                ),
                409: error_cases(
                    "The project's agents can't be changed, the name is taken, or the project "
                    "has the maximum number of agents.",
                    AgentsReadOnlyError,
                    AgentNameTakenError,
                    AgentLimitReachedError,
                ),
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
    description=(f"Removes the agent for good; {PUBLISHED_WITHIN}."),
    responses={
        204: {"description": "Agent removed."},
        **error_responses(
            {404: AGENT_NOT_FOUND, 409: AgentsReadOnlyError.detail, 422: VALIDATION_ERROR_RESPONSE}
        ),
    },
)
def remove_project_agent(
    project_id: ProjectIdPath, agent_id: AgentIdPath, session: SessionDep
) -> None:
    service.remove_agent(session, project_id, agent_id)
