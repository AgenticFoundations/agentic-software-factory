from typing import Any

from asf_http import problems

from asf_project_runtime.agents.errors import AgentNotFoundError
from asf_project_runtime.chats.errors import (
    AgentCannotChatError,
    ConversationNotFoundError,
    NotJsonError,
)

STATUS_CODES: problems.StatusCodes = {
    AgentNotFoundError: 404,
    ConversationNotFoundError: 404,
    AgentCannotChatError: 409,
    NotJsonError: 415,
}


def error_responses(*errors: problems.DocumentedError) -> dict[int | str, dict[str, Any]]:
    return problems.error_responses(STATUS_CODES, *errors)
