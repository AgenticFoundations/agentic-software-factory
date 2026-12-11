from asf_control_plane.errors import ControlPlaneError

# Every agent carries its definition into the project's published config, which has a size limit;
# this keeps a project far below it.
MAX_AGENTS_PER_PROJECT = 20


class AgentDefinitionNotFoundError(ControlPlaneError):
    status = 404
    detail = "No agent definition has this key."


class ProjectAgentNotFoundError(ControlPlaneError):
    status = 404
    detail = "The project has no agent with this id."


class AgentNameTakenError(ControlPlaneError):
    status = 409
    detail = "The project already has an agent with this name."


class AgentLimitReachedError(ControlPlaneError):
    status = 409
    detail = f"The project already has the maximum of {MAX_AGENTS_PER_PROJECT} agents."


class AgentsReadOnlyError(ControlPlaneError):
    status = 409
    detail = "The project is deleted or being deleted; its agents can't be changed."
