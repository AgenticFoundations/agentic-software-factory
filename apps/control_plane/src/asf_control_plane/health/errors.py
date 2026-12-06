from asf_control_plane.errors import ControlPlaneError


class DatabaseUnavailableError(ControlPlaneError):
    status = 503
    detail = "The database check failed."
