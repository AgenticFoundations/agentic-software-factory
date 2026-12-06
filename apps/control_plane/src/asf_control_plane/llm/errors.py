from asf_control_plane.errors import ControlPlaneError


class MaxTokensReachedError(ControlPlaneError):
    status = 502
    detail = "The model used all max_tokens before answering. Raise max_tokens."


class ModelAnswerUnusableError(ControlPlaneError):
    status = 502
    detail = "The model returned no usable answer."


class GatewayRejectedError(ControlPlaneError):
    status = 502
    detail = "The gateway rejected the request."


class ModelTemporarilyUnavailableError(ControlPlaneError):
    status = 503
    detail = "Model unavailable. Try again later."
