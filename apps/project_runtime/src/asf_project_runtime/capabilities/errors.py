from asf_project_runtime.errors import ProjectRuntimeError


class GitFailedError(ProjectRuntimeError):
    detail = "Git failed in the project's sandbox."


class WorkOffBranchError(ProjectRuntimeError):
    detail = "The run's last commit doesn't build on the commit it started from; nothing was saved."


class ChangedAfterApprovalError(ProjectRuntimeError):
    detail = "The task's work changed after it was approved; nothing was merged."


class WorkTooLargeError(ProjectRuntimeError):
    detail = (
        "The run's commits are too large to keep, likely installed packages or build output; "
        "nothing was saved."
    )


class SandboxLostError(ProjectRuntimeError):
    detail = "The project's sandbox stopped answering during the run."
