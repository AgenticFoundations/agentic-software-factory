from asf_project_runtime.errors import ProjectRuntimeError


class AgentCannotChatError(ProjectRuntimeError):
    detail = "This agent doesn't chat; only agents with the chat capability do."


class NotJsonError(ProjectRuntimeError):
    detail = "The body must be JSON, sent with `Content-Type: application/json`."


class ConversationNotFoundError(ProjectRuntimeError):
    detail = "The agent has no conversation with this thread id."
