from asf_project_runtime.errors import ProjectRuntimeError


class AgentNotFoundError(ProjectRuntimeError):
    detail = "The project has no agent with this id."
