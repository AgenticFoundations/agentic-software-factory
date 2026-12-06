from asf_control_plane.errors import DomainError


class ProjectNotFoundError(DomainError):
    status = 404
    detail = "Project not found."


class SlugTakenError(DomainError):
    status = 409
    detail = "The slug is already taken."


class UnknownAgentError(DomainError):
    status = 404
    detail = "A key in `agents` matches no agent definition."
