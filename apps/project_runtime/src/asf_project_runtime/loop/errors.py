from asf_project_runtime.errors import ProjectRuntimeError


class InvalidOutcomeError(ProjectRuntimeError):
    detail = (
        "A run ends with exactly one event that has a handler, or a deferral with the deferring "
        "agent's reopened event, and every event it emits is known and reaches its handler."
    )
