from typing import Any

from asf_http import problems
from asf_model_client import (
    GatewayRejectedError,
    MaxTokensReachedError,
    ModelAnswerUnusableError,
    ModelTemporarilyUnavailableError,
)

from asf_project_runtime.agents.errors import AgentNotFoundError, AgentRunTimedOutError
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
    AgentRunTimedOutError: 504,
    UnknownSandboxError: 404,
    ProjectHasNoReadySandboxError: 409,
    SandboxNotReadyError: 409,
    GatewayRejectedError: 502,
    MaxTokensReachedError: 502,
    ModelAnswerUnusableError: 502,
    SandboxCommandFailedError: 502,
    SandboxServiceRejectedError: 502,
    ModelTemporarilyUnavailableError: 503,
    SandboxesNotSetUpError: 503,
    SandboxServiceUnreachableError: 503,
    SandboxStoppedAnsweringError: 504,
}


def error_responses(*errors: problems.DocumentedError) -> dict[int | str, dict[str, Any]]:
    return problems.error_responses(STATUS_CODES, *errors)
