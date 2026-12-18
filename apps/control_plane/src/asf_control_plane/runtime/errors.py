from asf_control_plane.errors import ControlPlaneError


class RuntimePathError(ControlPlaneError):
    detail = "The path may not contain `.` or `..` segments."


class RuntimeDeletedError(ControlPlaneError):
    detail = "The project is deleted, and its runtime with it."


class RuntimeUnavailableError(ControlPlaneError):
    detail = "The project's runtime is unreachable. Try again later."
