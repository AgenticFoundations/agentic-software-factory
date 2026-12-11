from asf_control_plane.errors import ControlPlaneError


class AgentDefinitionNotFoundError(ControlPlaneError):
    status = 404
    detail = "No agent definition has this key."


class ProjectAgentNotFoundError(ControlPlaneError):
    status = 404
    detail = "The project has no agent with this id."


class AgentNameTakenError(ControlPlaneError):
    status = 409
    detail = "The project already has an agent with this name."
