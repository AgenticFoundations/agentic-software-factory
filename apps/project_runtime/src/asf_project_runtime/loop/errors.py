from asf_project_runtime.errors import ProjectRuntimeError


class InvalidOutcomeError(ProjectRuntimeError):
    detail = (
        "A run ends with exactly one event that has a handler, a deferral with the deferring "
        "agent's reopened event, or a record that ends a flow; every event it emits is known "
        "and names an agent to handle it."
    )
