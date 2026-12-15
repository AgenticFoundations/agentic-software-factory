from typing import Annotated

from fastapi import APIRouter, Depends, Request

from asf_project_runtime.api import schemas
from asf_project_runtime.sandboxes.base import SandboxesNotSetUpError, Workspaces

router = APIRouter()


def get_workspaces(request: Request) -> Workspaces | None:
    # The composition root stores the implementation on the app. A runtime that never started one
    # (no sandbox service configured) keeps starting bare; the route reports that once the request
    # body is known to be valid, so a malformed body is still answered as such.
    return getattr(request.app.state, "workspaces", None)


@router.post(
    "/run",
    summary="Run a command in a sandbox",
    description="Runs one bash command in one of the project's sandboxes and returns how it "
    "ended. Temporary, for testing sandbox access until agents have tools.",
    responses={
        200: {"description": "The command ran or timed out; a failing command still answers 200."},
        404: {"description": "The project has no sandbox with this id."},
        409: {
            "description": "No sandbox is ready: the project has none yet (or is stopped), or "
            "the one named is still starting."
        },
        502: {
            "description": "The sandbox service rejected the request, or the sandbox could not "
            "run the command."
        },
        503: {
            "description": "The sandbox service can't be reached, or sandboxes aren't set up for "
            "this runtime; retry later."
        },
        504: {"description": "The sandbox stopped answering before the command ended."},
    },
)
async def run_command(
    body: schemas.RunRequest,
    workspaces: Annotated[Workspaces | None, Depends(get_workspaces)],
) -> schemas.RunResponse:
    if workspaces is None:
        raise SandboxesNotSetUpError
    result = await workspaces.run(body.sandbox_id, body.command, body.timeout_seconds)
    return schemas.RunResponse(
        sandbox_id=result.sandbox_id,
        timed_out=result.timed_out,
        exit_code=result.exit_code,
        stdout=result.stdout,
        stderr=result.stderr,
    )
