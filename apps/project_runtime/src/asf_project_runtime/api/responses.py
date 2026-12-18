from typing import Any

from asf_http import problems

from asf_project_runtime.agents.errors import (
    AgentNotFoundError,
    ModelGatewayRejectedError,
    ModelMaxTokensUsedUpError,
    ModelNoAnswerError,
    ModelUnreachableError,
)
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

STATUS_CODES: problems.StatusCodes = {
    AgentNotFoundError: 404,
    UnknownSandboxError: 404,
    ProjectHasNoReadySandboxError: 409,
    SandboxNotReadyError: 409,
    ModelGatewayRejectedError: 502,
    ModelMaxTokensUsedUpError: 502,
    ModelNoAnswerError: 502,
    SandboxCommandFailedError: 502,
    SandboxServiceRejectedError: 502,
    ModelUnreachableError: 503,
    SandboxesNotSetUpError: 503,
    SandboxServiceUnreachableError: 503,
    SandboxStoppedAnsweringError: 504,
}


def error_responses(*errors: problems.DocumentedError) -> dict[int | str, dict[str, Any]]:
    return problems.error_responses(STATUS_CODES, *errors)
