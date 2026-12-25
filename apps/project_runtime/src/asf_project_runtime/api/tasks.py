from typing import Annotated

from fastapi import APIRouter, Path
from fastapi.exceptions import RequestValidationError

from asf_project_runtime.api import schemas
from asf_project_runtime.api.dependencies import WorkGraphDep
from asf_project_runtime.api.responses import error_responses
from asf_project_runtime.workgraph.board import board
from asf_project_runtime.workgraph.errors import TaskNotFoundError

router = APIRouter()


@router.get(
    "/tasks",
    summary="List the tasks",
    description=(
        "The board: every task the manager planned and hasn't deleted, all at once and in the "
        "order they were planned, each with its status and who holds it."
    ),
    responses={200: {"description": "The tasks."}},
)
async def list_tasks(graph: WorkGraphDep) -> schemas.TaskList:
    return schemas.TaskList(
        items=[
            schemas.Task.model_validate(task, from_attributes=True) for task in await board(graph)
        ]
    )


@router.get(
    "/tasks/{task_id}",
    summary="Get a task",
    description="One task on the board, as the list shows it.",
    responses={
        200: {"description": "The task."},
        **error_responses(TaskNotFoundError, RequestValidationError),
    },
)
async def get_task(
    task_id: Annotated[
        str, Path(description="The task's id, as the list gives it.", examples=["3f9a1c2e"])
    ],
    graph: WorkGraphDep,
) -> schemas.Task:
    task = next((t for t in await board(graph) if t.id == task_id), None)
    if task is None:
        raise TaskNotFoundError
    return schemas.Task.model_validate(task, from_attributes=True)
