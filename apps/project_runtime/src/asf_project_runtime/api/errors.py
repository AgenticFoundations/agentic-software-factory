from fastapi import Request
from fastapi_problem_details import ProblemResponse

from asf_project_runtime.agents.service import (
    AgentNotFoundError,
    ModelError,
    ModelGatewayRejectedError,
    ModelMaxTokensUsedUpError,
    ModelNoAnswerError,
    ModelUnreachableError,
)
from asf_project_runtime.sandboxes.base import (
    ProjectHasNoReadySandboxError,
    SandboxCommandFailedError,
    SandboxError,
    SandboxesNotSetUpError,
    SandboxNotReadyError,
    SandboxServiceRejectedError,
    SandboxServiceUnreachableError,
    SandboxStoppedAnsweringError,
    UnknownSandboxError,
)

# MRO lookup keeps a subclass of a mapped error from becoming a silent 500.
STATUS_CODES: dict[type[SandboxError | ModelError], int] = {
    SandboxesNotSetUpError: 503,
    AgentNotFoundError: 404,
    ProjectHasNoReadySandboxError: 409,
    SandboxNotReadyError: 409,
    UnknownSandboxError: 404,
    SandboxServiceUnreachableError: 503,
    SandboxServiceRejectedError: 502,
    SandboxCommandFailedError: 502,
    SandboxStoppedAnsweringError: 504,
    ModelGatewayRejectedError: 502,
    ModelMaxTokensUsedUpError: 502,
    ModelNoAnswerError: 502,
    ModelUnreachableError: 503,
}


async def handle_role_error(_request: Request, exc: Exception) -> ProblemResponse:
    for error_type in type(exc).__mro__:
        if error_type in STATUS_CODES:
            return ProblemResponse(STATUS_CODES[error_type], detail=str(exc))
    return ProblemResponse(500, detail="Internal error.")
