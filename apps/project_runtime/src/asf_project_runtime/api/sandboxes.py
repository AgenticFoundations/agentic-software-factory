from fastapi import APIRouter
from fastapi.exceptions import RequestValidationError

from asf_project_runtime.api import schemas
from asf_project_runtime.api.dependencies import SandboxRunnerDep
from asf_project_runtime.api.responses import error_responses
from asf_project_runtime.sandboxes.errors import (
    ProjectHasNoReadySandboxError,
    SandboxCommandFailedError,
    SandboxesNotSetUpError,
    SandboxNotReadyError,
    SandboxServiceRejectedError,
    SandboxServiceUnreachableError,
    SandboxStoppedAnsweringError,
    UnknownSandboxError,
)

router = APIRouter()


@router.post(
    "/run",
    summary="Run a command in a sandbox",
    description="Runs one bash command in one of the project's sandboxes and returns how it "
    "ended. Temporary, for testing sandbox access until agents have tools.",
    responses={
        200: {"description": "The command ran or timed out; a failing command still answers 200."},
        **error_responses(
            UnknownSandboxError,
            ProjectHasNoReadySandboxError,
            SandboxNotReadyError,
            RequestValidationError,
            SandboxServiceRejectedError,
            SandboxCommandFailedError,
            SandboxServiceUnreachableError,
            SandboxesNotSetUpError,
            SandboxStoppedAnsweringError,
        ),
    },
)
async def run_command(body: schemas.RunRequest, runner: SandboxRunnerDep) -> schemas.RunResponse:
    result = await runner.run(
        sandbox_id=body.sandbox_id, command=body.command, timeout_seconds=body.timeout_seconds
    )
    return schemas.RunResponse.model_validate(result, from_attributes=True)
