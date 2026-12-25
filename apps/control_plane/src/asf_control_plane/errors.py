from asf_http.problems import ServiceError


class ControlPlaneError(ServiceError):
    pass


class SandboxServiceRejectedError(ControlPlaneError):
    detail = "The sandbox service rejected the request."


class SandboxServiceUnavailableError(ControlPlaneError):
    detail = "The sandbox service is temporarily unavailable."
