from typing import Annotated

from asf_pagination.errors import InvalidCursorError
from asf_pagination.params import PageParams
from fastapi import APIRouter, Path, status
from fastapi.exceptions import RequestValidationError

from asf_control_plane.common import EXAMPLE_SANDBOX_ID
from asf_control_plane.dependencies import SandboxStatusReaderDep
from asf_control_plane.errors import (
    SandboxServiceRejectedError,
    SandboxServiceUnavailableError,
)
from asf_control_plane.params import ProjectIdPath
from asf_control_plane.projects.errors import ProjectNotFoundError
from asf_control_plane.projects.schemas import ProjectList
from asf_control_plane.responses import error_responses
from asf_control_plane.sandboxes.errors import SandboxNotFoundError
from asf_control_plane.sandboxes.schemas import Sandbox, SandboxList

router = APIRouter(prefix="/admin", tags=["admin"])

SandboxIdPath = Annotated[
    str,
    Path(description="Sandbox id, as listed for the project.", examples=[EXAMPLE_SANDBOX_ID]),
]


@router.get(
    "/projects",
    summary="List all projects",
    description="Every project, including deleted ones, newest first.",
    responses={
        200: {"description": "A page of projects."},
        **error_responses(RequestValidationError, NotImplementedError),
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
        **error_responses(
            InvalidCursorError,
            RequestValidationError,
            SandboxServiceRejectedError,
            SandboxServiceUnavailableError,
        ),
    },
)
def list_all_sandboxes(page: PageParams, reader: SandboxStatusReaderDep) -> SandboxList:
    statuses, next_cursor = reader.list_sandboxes(None, page.limit, page.cursor)
    items = [Sandbox.model_validate(s, from_attributes=True) for s in statuses]
    return SandboxList(items=items, next_cursor=next_cursor)


@router.delete(
    "/projects/{project_id}/sandboxes/{sandbox_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Force-delete a sandbox",
    description=(
        "Deletes a stuck sandbox. The project's files are kept, and the "
        "sandbox is recreated if the project still needs it."
    ),
    responses={
        204: {"description": "Sandbox deleted."},
        **error_responses(
            ProjectNotFoundError,
            SandboxNotFoundError,
            RequestValidationError,
            NotImplementedError,
        ),
    },
)
def force_delete_sandbox(project_id: ProjectIdPath, sandbox_id: SandboxIdPath) -> None:
    raise NotImplementedError
