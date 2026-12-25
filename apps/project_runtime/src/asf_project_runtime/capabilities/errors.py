from asf_project_runtime.errors import ProjectRuntimeError


class GitFailedError(ProjectRuntimeError):
    detail = "Git failed in the project's sandbox."


class WorkNotKeptError(ProjectRuntimeError):
    """Work the run's agent made in a way that can't be kept; another attempt can avoid it."""


class WorkOffBranchError(WorkNotKeptError):
    detail = (
        "The run's last commit doesn't build on the commit it started from; nothing was saved. "
        "Commit on top of it; don't reset, rebase or check out other commits."
    )


class ChangedAfterApprovalError(WorkNotKeptError):
    detail = "The task's work changed after it was approved; nothing was merged."


class WorkTooLargeError(WorkNotKeptError):
    detail = (
        "The run's commits are too large to keep, likely installed packages or build output; "
        "nothing was saved."
    )


class SandboxLostError(ProjectRuntimeError):
    detail = "The project's sandbox stopped answering during the run."
