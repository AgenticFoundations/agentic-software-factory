from asf_project_runtime.errors import ProjectRuntimeError


class AgentNotFoundError(ProjectRuntimeError):
    detail = "The project has no agent with this id."


class AgentRunTimedOutError(ProjectRuntimeError):
    detail = "The agent ran out of time; ask for a smaller step."
