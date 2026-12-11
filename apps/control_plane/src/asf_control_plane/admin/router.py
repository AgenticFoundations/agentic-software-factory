from typing import Annotated

from fastapi import APIRouter, Path, status

from asf_control_plane.common import EXAMPLE_SANDBOX_NAME
from asf_control_plane.params import PageParams, ProjectIdPath
from asf_control_plane.projects.schemas import ProjectList
from asf_control_plane.responses import (
    NOT_IMPLEMENTED_RESPONSES,
    VALIDATION_ERROR_RESPONSE,
    error_responses,
)
from asf_control_plane.sandboxes.schemas import SandboxList

router = APIRouter(prefix="/admin", tags=["admin"], responses=NOT_IMPLEMENTED_RESPONSES)

SandboxNamePath = Annotated[
    str,
    Path(description="Sandbox name, as listed for the project.", examples=[EXAMPLE_SANDBOX_NAME]),
]


@router.get(
    "/projects",
    summary="List all projects",
    description="Every project, including deleted ones, newest first.",
    responses={
        200: {"description": "A page of projects."},
        **error_responses({422: VALIDATION_ERROR_RESPONSE}),
    },
)
def list_all_projects(page: PageParams) -> ProjectList:
    raise NotImplementedError


@router.get(
    "/sandboxes",
    summary="List all sandboxes",
    description="Sandboxes across all projects, as they are now.",
    responses={
        200: {"description": "A page of sandboxes."},
        **error_responses({422: VALIDATION_ERROR_RESPONSE}),
    },
)
def list_all_sandboxes(page: PageParams) -> SandboxList:
    raise NotImplementedError


@router.delete(
    "/projects/{project_id}/sandboxes/{sandbox_name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Force-delete a sandbox",
    description=(
        "Deletes a stuck sandbox. The project's files are kept, and the "
        "sandbox is recreated if the project still needs it."
    ),
    responses={
        204: {"description": "Sandbox deleted."},
        **error_responses({404: "Project or sandbox not found.", 422: VALIDATION_ERROR_RESPONSE}),
    },
)
def force_delete_sandbox(project_id: ProjectIdPath, sandbox_name: SandboxNamePath) -> None:
    raise NotImplementedError
