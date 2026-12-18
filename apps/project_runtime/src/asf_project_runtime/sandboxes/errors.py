from asf_project_runtime.errors import ProjectRuntimeError


class SandboxesNotSetUpError(ProjectRuntimeError):
    detail = "Sandboxes aren't set up for this runtime."


class ProjectHasNoReadySandboxError(ProjectRuntimeError):
    detail = "The project has no sandboxes ready yet."


class SandboxNotReadyError(ProjectRuntimeError):
    detail = "The sandbox isn't ready yet."


class UnknownSandboxError(ProjectRuntimeError):
    detail = "The project has no sandbox with this id."


class SandboxServiceUnreachableError(ProjectRuntimeError):
    detail = "The sandbox service can't be reached; retry later."


class SandboxServiceRejectedError(ProjectRuntimeError):
    detail = "The sandbox service rejected the request."


class SandboxCommandFailedError(ProjectRuntimeError):
    detail = "The sandbox could not run the command."


class SandboxStoppedAnsweringError(ProjectRuntimeError):
    detail = "The sandbox stopped answering."
