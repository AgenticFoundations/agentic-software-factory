from asf_project_runtime.errors import ProjectRuntimeError


class RepositoryChangedError(ProjectRuntimeError):
    detail = "Another run changed the project's code meanwhile; run this one again."


class NotACommitError(ProjectRuntimeError):
    detail = "That is not a full commit id."
