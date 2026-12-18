from asf_control_plane.errors import ControlPlaneError


class MaxTokensReachedError(ControlPlaneError):
    detail = "The model used all max_tokens before answering. Raise max_tokens."


class ModelAnswerUnusableError(ControlPlaneError):
    detail = "The model returned no usable answer."


class GatewayRejectedError(ControlPlaneError):
    detail = "The gateway rejected the request: bad key, unknown model alias or prompt too long."


class ModelTemporarilyUnavailableError(ControlPlaneError):
    detail = "The model is unreachable, overloaded or rate-limited. Try again later."
