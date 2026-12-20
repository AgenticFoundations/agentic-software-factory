from asf_project_runtime.errors import ProjectRuntimeError


class SandboxesNotSetUpError(ProjectRuntimeError):
    detail = "Sandboxes aren't set up for this runtime."


class ProjectHasNoReadySandboxError(ProjectRuntimeError):
    detail = "The project has no sandboxes ready yet."


class SandboxNotReadyError(ProjectRuntimeError):
    detail = "The sandbox isn't ready yet."


class SandboxStoppedError(ProjectRuntimeError):
    detail = "The sandbox stopped; the next call uses another of the project's sandboxes."


class SandboxServiceUnreachableError(ProjectRuntimeError):
    detail = "The sandbox service can't be reached; retry later."


class SandboxServiceRejectedError(ProjectRuntimeError):
    detail = "The sandbox service rejected the request."


class SandboxStoppedAnsweringError(ProjectRuntimeError):
    detail = "The sandbox stopped answering."
