from asf_control_plane.errors import ControlPlaneError


class ProjectNotFoundError(ControlPlaneError):
    status = 404
    detail = "Project not found."


class SlugTakenError(ControlPlaneError):
    status = 409
    detail = "The slug is already taken."
