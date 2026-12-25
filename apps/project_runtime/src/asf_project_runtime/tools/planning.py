from typing import Annotated
from uuid import uuid4

from pydantic import BaseModel, Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.run_work import RunWork
from asf_project_runtime.tools.board import Task, board
from asf_project_runtime.workgraph.base import Emitted, WorkGraph
from asf_project_runtime.workgraph.event_types import (
    PLAN_COMPLETED,
    TASK_ASSIGNED,
    TASK_CREATED,
    TASK_DELETED,
    TASK_UPDATED,
)

NO_TASK = "No task on the board has the id `{task_id}`; list the tasks to find it."
DONE = "Task `{task_id}` is done; create a new task for more work."
NOT_TO_DO = "Task `{task_id}` is {status}; only a task to do can be assigned."
BUSY = "`{assignee}` is still on task `{task_id}`; assign the next task once that one ends."
NOBODY = "No one in the team is `{assignee}`; name a role's key, such as `developer`."


class TaskFields(BaseModel):
    title: str = Field(description="What the task delivers, in a few words.")
    description: str = Field(
        description=(
            "The parts of the design it builds, the files it creates or changes, and the names, "
            "inputs and outputs other tasks rely on."
        )
    )
    acceptance_criteria: list[str] = Field(
        description="Scenarios a tester can run to prove it, each naming its requirement id."
    )
    requirement_ids: list[str] = Field(description="The ids of the requirements it meets.")


TaskId = Annotated[str, Field(description="The task's id, as listed.")]


class PlanningTools:
    def __init__(self, graph: WorkGraph) -> None:
        self._graph = graph

    async def list_tasks(self) -> list[Task]:
        """The tasks on the board, in the order they were created, each with its status."""
        return await board(self._graph)

    async def create_task(self, ctx: RunContext[RunWork], task: TaskFields) -> str:
        """Add a task to the board, to do."""
        task_id = uuid4().hex[:8]
        payload: dict[str, JsonValue] = task.model_dump()
        ctx.deps.add(Emitted(TASK_CREATED, task=task_id, payload=payload))
        return f"Created task `{task_id}`."

    async def update_task(self, ctx: RunContext[RunWork], task_id: TaskId, task: TaskFields) -> str:
        """Replace what a task not yet done says; a blocked one goes back to to do."""
        await self._unfinished(ctx, task_id)
        payload: dict[str, JsonValue] = task.model_dump()
        return ctx.deps.add(Emitted(TASK_UPDATED, task=task_id, payload=payload))

    async def delete_task(self, ctx: RunContext[RunWork], task_id: TaskId) -> str:
        """Take a task not yet done off the board."""
        await self._unfinished(ctx, task_id)
        return ctx.deps.add(Emitted(TASK_DELETED, task=task_id))

    async def assign_task(
        self,
        ctx: RunContext[RunWork],
        task_id: TaskId,
        assignee: Annotated[
            str,
            Field(description="Who builds it: a role's key, such as `developer`, or a name."),
        ],
    ) -> str:
        """Give a task to do to a developer to build, and end your run."""
        task = await self._unfinished(ctx, task_id)
        if task.status != "to_do" or task.assignee is not None:
            status = "already assigned" if task.status == "to_do" else task.status
            raise ModelRetry(NOT_TO_DO.format(task_id=task_id, status=status.replace("_", " ")))
        name = ctx.deps.resolve(assignee) if ctx.deps.resolve is not None else assignee
        if name is None:
            raise ModelRetry(NOBODY.format(assignee=assignee))
        held = next((t for t in await board(self._graph) if t.assignee == name), None)
        if held is not None:
            raise ModelRetry(BUSY.format(assignee=assignee, task_id=held.id))
        payload: dict[str, JsonValue] = {"assignee": name}
        return ctx.deps.hand_on(Emitted(TASK_ASSIGNED, task=task_id, payload=payload))

    async def complete_plan(self, ctx: RunContext[RunWork]) -> str:
        """Record that no task is left to assign, and end your run."""
        return ctx.deps.hand_on(Emitted(PLAN_COMPLETED))

    async def _unfinished(self, ctx: RunContext[RunWork], task_id: str) -> Task:
        # A task this run created isn't on the board until the run is saved.
        created = next(
            (e for e in ctx.deps.emitted if e.type == TASK_CREATED and e.task == task_id), None
        )
        if created is not None:
            return Task(task_id, "", "", [], [])
        task = next((t for t in await board(self._graph) if t.id == task_id), None)
        if task is None:
            raise ModelRetry(NO_TASK.format(task_id=task_id))
        if task.status == "done":
            raise ModelRetry(DONE.format(task_id=task_id))
        return task
