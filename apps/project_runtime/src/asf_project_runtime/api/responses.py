from typing import Any

from asf_http import problems

from asf_project_runtime.agents.errors import AgentNotFoundError
from asf_project_runtime.chats.errors import AgentCannotChatError, ConversationNotFoundError
from asf_project_runtime.sandboxes.errors import (
    ProjectHasNoReadySandboxError,
    SandboxesNotSetUpError,
    SandboxNotReadyError,
    SandboxServiceRejectedError,
    SandboxServiceUnreachableError,
    SandboxStoppedAnsweringError,
)

STATUS_CODES: problems.StatusCodes = {
    AgentNotFoundError: 404,
    ConversationNotFoundError: 404,
    AgentCannotChatError: 409,
    ProjectHasNoReadySandboxError: 409,
    SandboxNotReadyError: 409,
    SandboxServiceRejectedError: 502,
    SandboxesNotSetUpError: 503,
    SandboxServiceUnreachableError: 503,
    SandboxStoppedAnsweringError: 504,
}


def error_responses(*errors: problems.DocumentedError) -> dict[int | str, dict[str, Any]]:
    return problems.error_responses(STATUS_CODES, *errors)
