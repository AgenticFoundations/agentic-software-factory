from asf_project_runtime.errors import ProjectRuntimeError


class TaskNotFoundError(ProjectRuntimeError):
    detail = "No task with this id is on the board."
