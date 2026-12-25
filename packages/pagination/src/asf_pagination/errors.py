from asf_http.problems import ServiceError


class InvalidCursorError(ServiceError):
    detail = "The cursor is invalid."
