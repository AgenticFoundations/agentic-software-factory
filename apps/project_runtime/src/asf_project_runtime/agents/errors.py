from asf_project_runtime.errors import ProjectRuntimeError


class AgentNotFoundError(ProjectRuntimeError):
    detail = "The project has no agent with this id."


class AgentRunTooLongError(ProjectRuntimeError):
    detail = "The agent ran out of time or steps; ask for a smaller step."
