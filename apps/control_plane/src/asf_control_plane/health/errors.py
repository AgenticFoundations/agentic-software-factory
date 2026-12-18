from asf_control_plane.errors import ControlPlaneError


class DatabaseUnavailableError(ControlPlaneError):
    detail = "The database check failed."
