from asf_control_plane.errors import ControlPlaneError


class RuntimePathError(ControlPlaneError):
    status = 400
    detail = "The path may not contain `.` or `..` segments."


class RuntimeDeletedError(ControlPlaneError):
    status = 409
    detail = "The project is deleted, and its runtime with it."


class RuntimeUnavailableError(ControlPlaneError):
    status = 503
    detail = "The project's runtime is unreachable. Try again later."
