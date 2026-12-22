from asf_project_runtime.errors import ProjectRuntimeError


class ConversationNotFoundError(ProjectRuntimeError):
    detail = "The agent has no conversation with this id."


class InvalidUserResponseError(ProjectRuntimeError):
    detail = (
        "The response doesn't fit an open question of the agent's: answer one of its open tool "
        "calls in that tool's response format, or decline it."
    )


class ConversationChangedError(ProjectRuntimeError):
    detail = (
        "The conversation changed after the client last loaded it, so this turn didn't count: "
        "reload the conversation and send it again."
    )


class RunIdTakenError(ProjectRuntimeError):
    detail = "The conversation already has a run with this run id: give each run a new id."
