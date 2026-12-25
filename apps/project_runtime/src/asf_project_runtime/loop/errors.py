from asf_project_runtime.errors import ProjectRuntimeError


class InvalidOutcomeError(ProjectRuntimeError):
    # Told to the agent whose run it refused, so in the words of its instructions.
    detail = (
        "It didn't end with exactly one of the tools your instructions name for ending the run; "
        "do the work, then end with one of them."
    )
