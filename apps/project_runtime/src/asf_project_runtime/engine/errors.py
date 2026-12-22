from asf_project_runtime.errors import ProjectRuntimeError


class ConversationNotFoundError(ProjectRuntimeError):
    detail = "The agent has no conversation with this thread id."


class InvalidUserResponseError(ProjectRuntimeError):
    detail = (
        "The response doesn't fit what the agent asked: send it in the tool's response format, or "
        "decline."
    )


class ConversationChangedError(ProjectRuntimeError):
    detail = (
        "The conversation changed after the client last loaded it, so this turn didn't count: "
        "reload the conversation and send it again."
    )


class RunIdTakenError(ProjectRuntimeError):
    detail = "The conversation already has a run with this run id: give each run a new id."
