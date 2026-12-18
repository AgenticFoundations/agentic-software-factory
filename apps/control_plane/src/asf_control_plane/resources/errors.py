from asf_control_plane.errors import ControlPlaneError


class ResourcesConflictError(ControlPlaneError):
    detail = "The project's name is already used by resources outside ASF."


class ResourcesRejectedError(ControlPlaneError):
    detail = "The project's resources could not be set up or removed."


class ResourcesNotStartingError(ControlPlaneError):
    detail = "The project's runtime does not start."


class ResourcesUnavailableError(ControlPlaneError):
    detail = "Project resources are temporarily unavailable."
