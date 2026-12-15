from typing import Annotated

from fastapi import APIRouter, Depends, Request

from asf_project_runtime.api import schemas
from asf_project_runtime.sandboxes.base import SandboxRunner

router = APIRouter()


def get_sandbox_runner(request: Request) -> SandboxRunner:
    return request.app.state.sandbox_runner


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
    body: schemas.RunRequest, runner: Annotated[SandboxRunner, Depends(get_sandbox_runner)]
) -> schemas.RunResponse:
    result = await runner.run(
        sandbox_id=body.sandbox_id, command=body.command, timeout_seconds=body.timeout_seconds
    )
    return schemas.RunResponse.model_validate(result, from_attributes=True)
