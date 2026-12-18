from asf_project_runtime.errors import ProjectRuntimeError


class ModelGatewayRejectedError(ProjectRuntimeError):
    detail = "The gateway rejected the request: bad key, unknown model alias or prompt too long."


class ModelMaxTokensUsedUpError(ProjectRuntimeError):
    detail = "The model used all max_tokens before answering."


class ModelNoAnswerError(ProjectRuntimeError):
    detail = "The model returned no usable answer."


class ModelUnreachableError(ProjectRuntimeError):
    detail = "The model is unreachable, overloaded or rate-limited. Try again later."


class AgentNotFoundError(ProjectRuntimeError):
    detail = "The project has no agent with this id."
