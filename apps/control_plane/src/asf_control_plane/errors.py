from asf_http.problems import ServiceError


class ControlPlaneError(ServiceError):
    pass


class InvalidCursorError(ControlPlaneError):
    detail = "The cursor is invalid."


class SandboxServiceRejectedError(ControlPlaneError):
    detail = "The sandbox service rejected the request."


class SandboxServiceUnavailableError(ControlPlaneError):
    detail = "The sandbox service is temporarily unavailable."
