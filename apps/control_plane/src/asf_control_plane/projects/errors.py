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


class ClusterRejectedError(ControlPlaneError):
    status = 502
    detail = "The cluster rejected the request."


class ClusterUnavailableError(ControlPlaneError):
    status = 503
    detail = "The cluster is unreachable. Try again later."
