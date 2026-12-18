from fastapi import APIRouter

from asf_project_runtime.agents import service
from asf_project_runtime.api import schemas
from asf_project_runtime.api.dependencies import AgentsPathDep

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
def list_agents(agents_path: AgentsPathDep) -> schemas.ProjectAgentList:
    return schemas.ProjectAgentList(
        items=[
            schemas.ProjectAgent.model_validate(agent, from_attributes=True)
            for agent in service.read_agents(agents_path)
        ]
    )
