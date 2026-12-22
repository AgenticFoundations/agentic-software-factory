from fastapi import APIRouter

from asf_project_runtime.api import schemas
from asf_project_runtime.api.dependencies import AgentRegistryDep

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
def list_agents(registry: AgentRegistryDep) -> schemas.ProjectAgentList:
    return schemas.ProjectAgentList(
        items=[
            schemas.ProjectAgent.model_validate(agent.definition, from_attributes=True)
            for agent in registry.list_agents()
        ]
    )
