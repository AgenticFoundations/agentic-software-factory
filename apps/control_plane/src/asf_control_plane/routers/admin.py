from typing import Annotated

from fastapi import APIRouter, Path, status

from asf_control_plane.routers.params import PageParams, ProjectIdPath
from asf_control_plane.routers.responses import NOT_IMPLEMENTED_RESPONSES, error_responses
from asf_control_plane.schemas.common import EXAMPLE_SANDBOX_NAME
from asf_control_plane.schemas.projects import ProjectList
from asf_control_plane.schemas.sandboxes import SandboxList

router = APIRouter(prefix="/admin", tags=["admin"], responses=NOT_IMPLEMENTED_RESPONSES)

SandboxNamePath = Annotated[
    str,
    Path(description="Sandbox name, as listed for the project.", examples=[EXAMPLE_SANDBOX_NAME]),
]


@router.get(
    "/projects",
    summary="List all projects",
    description="Every project, including deleted ones, newest first.",
    responses={200: {"description": "A page of projects."}},
)
def list_all_projects(page: PageParams) -> ProjectList:
    raise NotImplementedError


@router.get(
    "/sandboxes",
    summary="List all sandboxes",
    description="Sandboxes across all projects, live from Kubernetes.",
    responses={200: {"description": "A page of sandboxes."}},
)
def list_all_sandboxes(page: PageParams) -> SandboxList:
    raise NotImplementedError


@router.delete(
    "/projects/{project_id}/sandboxes/{sandbox_name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Force-delete a sandbox",
    description=(
        "Deletes a stuck sandbox. The project's files stay in its workspace volume, and the "
        "sandbox is recreated if the project still needs it."
    ),
    responses={
        204: {"description": "Sandbox deleted."},
        **error_responses({404: "Project or sandbox not found."}),
    },
)
def force_delete_sandbox(project_id: ProjectIdPath, sandbox_name: SandboxNamePath) -> None:
    raise NotImplementedError
