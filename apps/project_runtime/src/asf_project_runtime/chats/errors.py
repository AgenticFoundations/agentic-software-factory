from asf_project_runtime.errors import ProjectRuntimeError


class AgentCannotChatError(ProjectRuntimeError):
    detail = "This agent doesn't chat; only agents with the chat capability do."


class NotJsonError(ProjectRuntimeError):
    detail = "The body must be JSON, sent with `Content-Type: application/json`."


class EmptyMessageError(ProjectRuntimeError):
    detail = "The message is empty: send text, or a file of a kind the agent accepts."
