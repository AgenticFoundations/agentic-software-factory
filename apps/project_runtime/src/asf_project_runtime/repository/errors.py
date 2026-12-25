from asf_project_runtime.errors import ProjectRuntimeError


class RepositoryChangedError(ProjectRuntimeError):
    detail = "Another run changed the project's code meanwhile; run this one again."


class RepositoryCommandFailedError(ProjectRuntimeError):
    detail = "Git failed in the project's sandbox."
