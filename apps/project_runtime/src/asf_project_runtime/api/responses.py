from typing import Any

from asf_http import problems
from asf_pagination.errors import InvalidCursorError

from asf_project_runtime.agents.errors import AgentNotFoundError
from asf_project_runtime.chats.errors import AgentCannotChatError, EmptyMessageError, NotJsonError
from asf_project_runtime.engine.errors import (
    ConversationChangedError,
    ConversationNotFoundError,
    InvalidUserResponseError,
    RunIdTakenError,
)
from asf_project_runtime.workgraph.errors import TaskNotFoundError

STATUS_CODES: problems.StatusCodes = {
    AgentNotFoundError: 404,
    ConversationNotFoundError: 404,
    TaskNotFoundError: 404,
    InvalidCursorError: 400,
    AgentCannotChatError: 409,
    NotJsonError: 415,
    InvalidUserResponseError: 422,
    EmptyMessageError: 422,
    ConversationChangedError: 409,
    RunIdTakenError: 409,
}


def error_responses(*errors: problems.DocumentedError) -> dict[int | str, dict[str, Any]]:
    return problems.error_responses(STATUS_CODES, *errors)
