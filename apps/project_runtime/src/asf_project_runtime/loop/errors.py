from asf_project_runtime.errors import ProjectRuntimeError


class InvalidOutcomeError(ProjectRuntimeError):
    detail = (
        "A run ends with exactly one event that has a handler, a deferral with the deferring "
        "agent's reopened event, or no such event but one record that ends the flow of the event "
        "it answers, with any records nobody acts on; every event it emits is known, and every "
        "one with a handler routes to an agent."
    )
