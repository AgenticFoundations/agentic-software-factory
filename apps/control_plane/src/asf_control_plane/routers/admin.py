"""Admin: everything provisioned, across projects. Resources only, never project content."""

from typing import Annotated

from fastapi import APIRouter, Path, status

from asf_control_plane.routers.params import PageParams, ProjectIdPath
from asf_control_plane.routers.responses import errors
from asf_control_plane.routers.stubs import NOT_IMPLEMENTED, not_implemented
from asf_control_plane.schemas.projects import ProjectList
from asf_control_plane.schemas.sandboxes import SandboxList

router = APIRouter(prefix="/admin", tags=["admin"])

SandboxNamePath = Annotated[str, Path(description="Sandbox pod name.", examples=["sandbox-7xk2p"])]


@router.get(
    "/projects",
    summary="List all projects",
    description="Every project, including deleted ones.",
    responses={200: {"description": "All projects."}, **NOT_IMPLEMENTED},
)
def list_all_projects(page: PageParams) -> ProjectList:
    not_implemented()


@router.get(
    "/sandboxes",
    summary="List all sandboxes",
    description="Sandbox pods across all projects, live from Kubernetes.",
    responses={200: {"description": "All sandboxes."}, **NOT_IMPLEMENTED},
)
def list_all_sandboxes(page: PageParams) -> SandboxList:
    not_implemented()


@router.delete(
    "/projects/{project_id}/sandboxes/{sandbox_name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Force-delete a sandbox",
    description=(
        "Deletes a stuck sandbox pod. The project's files stay in its workspace volume; the "
        "sandbox is recreated if the project still needs it."
    ),
    responses={
        204: {"description": "Sandbox deleted."},
        **errors({404: "Project or sandbox not found."}),
        **NOT_IMPLEMENTED,
    },
)
def force_delete_sandbox(project_id: ProjectIdPath, sandbox_name: SandboxNamePath) -> None:
    not_implemented()
