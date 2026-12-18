from asf_control_plane.errors import ControlPlaneError


class ProjectNotFoundError(ControlPlaneError):
    detail = "Project not found."


class SlugTakenError(ControlPlaneError):
    detail = "The slug is already taken."


class ProjectNotActiveError(ControlPlaneError):
    detail = "The project is not active."


class ProjectNotStoppedError(ControlPlaneError):
    detail = "The project is not stopped."


class ProjectDeletedError(ControlPlaneError):
    detail = "The project is already deleted."


class ProjectNotDeletedError(ControlPlaneError):
    detail = "The project is not deleted."
