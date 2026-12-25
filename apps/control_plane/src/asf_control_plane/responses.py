from typing import Any

from asf_http import problems
from asf_model_client import (
    GatewayRejectedError,
    MaxTokensReachedError,
    ModelAnswerUnusableError,
    ModelTemporarilyUnavailableError,
    PromptTooLongError,
)
from asf_pagination.errors import InvalidCursorError

from asf_control_plane.agents.errors import (
    AgentDefinitionNotFoundError,
    AgentLimitReachedError,
    AgentNameTakenError,
    AgentsReadOnlyError,
    ProjectAgentNotFoundError,
)
from asf_control_plane.errors import (
    SandboxServiceRejectedError,
    SandboxServiceUnavailableError,
)
from asf_control_plane.health.errors import DatabaseUnavailableError
from asf_control_plane.projects.errors import (
    ProjectDeletedError,
    ProjectNotActiveError,
    ProjectNotDeletedError,
    ProjectNotFoundError,
    ProjectNotStoppedError,
    SlugTakenError,
)
from asf_control_plane.resources.errors import (
    ResourcesConflictError,
    ResourcesNotStartingError,
    ResourcesRejectedError,
    ResourcesUnavailableError,
)
from asf_control_plane.runtime.errors import (
    RuntimeDeletedError,
    RuntimePathError,
    RuntimeUnavailableError,
)
from asf_control_plane.sandboxes.errors import SandboxNotFoundError

STATUS_CODES: problems.StatusCodes = {
    InvalidCursorError: 400,
    RuntimePathError: 400,
    AgentDefinitionNotFoundError: 404,
    ProjectAgentNotFoundError: 404,
    ProjectNotFoundError: 404,
    SandboxNotFoundError: 404,
    AgentLimitReachedError: 409,
    AgentNameTakenError: 409,
    AgentsReadOnlyError: 409,
    ProjectDeletedError: 409,
    ProjectNotActiveError: 409,
    ProjectNotDeletedError: 409,
    ProjectNotStoppedError: 409,
    ResourcesConflictError: 409,
    RuntimeDeletedError: 409,
    SlugTakenError: 409,
    GatewayRejectedError: 502,
    MaxTokensReachedError: 502,
    ModelAnswerUnusableError: 502,
    PromptTooLongError: 502,
    ResourcesNotStartingError: 502,
    ResourcesRejectedError: 502,
    SandboxServiceRejectedError: 502,
    DatabaseUnavailableError: 503,
    ModelTemporarilyUnavailableError: 503,
    ResourcesUnavailableError: 503,
    RuntimeUnavailableError: 503,
    SandboxServiceUnavailableError: 503,
}


def error_responses(*errors: problems.DocumentedError) -> dict[int | str, dict[str, Any]]:
    return problems.error_responses(STATUS_CODES, *errors)


def created_response(description: str) -> dict[str, Any]:
    return {
        "description": description,
        "headers": {
            "Location": {
                "description": "URL of the created resource.",
                "schema": {"type": "string"},
            }
        },
    }
