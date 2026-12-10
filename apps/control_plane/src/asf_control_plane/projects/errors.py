from asf_control_plane.errors import ControlPlaneError


class ProjectNotFoundError(ControlPlaneError):
    status = 404
    detail = "Project not found."


class SlugTakenError(ControlPlaneError):
    status = 409
    detail = "The slug is already taken."


class ProjectNotActiveError(ControlPlaneError):
    status = 409
    detail = "The project is not active."


class ProjectNotStoppedError(ControlPlaneError):
    status = 409
    detail = "The project is not stopped."


class ProjectDeletedError(ControlPlaneError):
    status = 409
    detail = "The project is already deleted."


class ProjectNotDeletedError(ControlPlaneError):
    status = 409
    detail = "The project is not deleted."
