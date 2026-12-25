from typing import Annotated
from uuid import uuid4

from pydantic import BaseModel, Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.run_work import RunWork
from asf_project_runtime.tools.escalations import defer
from asf_project_runtime.workgraph.base import Emitted, WorkGraph
from asf_project_runtime.workgraph.board import Task, board, find_task
from asf_project_runtime.workgraph.event_types import (
    ESCALATION_DEFERRED,
    PLAN_COMPLETED,
    PLAN_REOPENED,
    TASK_ASSIGNED,
    TASK_CREATED,
    TASK_DELETED,
    TASK_UPDATED,
)

NO_TASK = "No task on the board has the id `{task_id}`; list the tasks to find it."
DONE = "Task `{task_id}` is done; create a new task for more work."
NOT_TO_DO = (
    "Task `{task_id}` is {status}; only a task to do that nobody holds can be assigned. Update a "
    "blocked task first, or pick another."
)
BUSY = (
    "`{assignee}` is still on task `{task_id}`: end your run with `complete_plan`, and assign the "
    "next task once that one ends."
)
NOBODY = "No one in the team is `{assignee}`; name a role's key, such as `developer`."
ASSIGN_FIRST = "Nobody is on a task and task `{task_id}` is to do: assign it with `assign_task`."
OR_WAIT = " If it waits for blocked task `{blocked_id}`, call `complete_plan` again."
NOT_TO_REOPEN = (
    "Reopen the plan only on an escalation it must change for; change the tasks now and end as "
    "your instructions say for its event."
)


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
    """The manager's tools; each sees the board with the run's own changes on it."""

    def __init__(self, graph: WorkGraph) -> None:
        self._graph = graph

    async def list_tasks(self, ctx: RunContext[RunWork]) -> list[Task]:
        """Lists the tasks on the board, in the order they were created, each with its status."""
        return await board(self._graph, ctx.deps.emitted)

    async def create_task(self, ctx: RunContext[RunWork], task: TaskFields) -> str:
        """Adds a task to the board, to do."""
        task_id = uuid4().hex[:8]
        payload: dict[str, JsonValue] = task.model_dump()
        ctx.deps.add(Emitted(TASK_CREATED, task=task_id, payload=payload))
        return f"Created task `{task_id}`."

    async def update_task(self, ctx: RunContext[RunWork], task_id: TaskId, task: TaskFields) -> str:
        """Replaces what a task not yet done says; a blocked one goes back to to do."""
        await self._unfinished(ctx, task_id)
        payload: dict[str, JsonValue] = task.model_dump()
        return ctx.deps.add(Emitted(TASK_UPDATED, task=task_id, payload=payload))

    async def delete_task(self, ctx: RunContext[RunWork], task_id: TaskId) -> str:
        """Takes a task not yet done off the board; its developer is free for the next one."""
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
        """Gives a task to do to a developer to build, and ends your run."""
        task = await self._unfinished(ctx, task_id)
        if task.status != "to_do" or task.assignee is not None:
            status = "already assigned" if task.status == "to_do" else task.status
            raise ModelRetry(NOT_TO_DO.format(task_id=task_id, status=status.replace("_", " ")))
        name = ctx.deps.resolve(assignee) if ctx.deps.resolve is not None else assignee
        if name is None:
            raise ModelRetry(NOBODY.format(assignee=assignee))
        tasks = await board(self._graph, ctx.deps.emitted)
        if (held := next((t for t in tasks if t.assignee == name), None)) is not None:
            raise ModelRetry(BUSY.format(assignee=assignee, task_id=held.id))
        payload: dict[str, JsonValue] = {"assignee": name}
        return ctx.deps.hand_on(Emitted(TASK_ASSIGNED, task=task_id, payload=payload))

    async def complete_plan(self, ctx: RunContext[RunWork]) -> str:
        """Records that nothing can be assigned now, and ends your run.

        That is when no task is left to do, a developer is still on one, the rest wait for a
        blocked one, or, after a deferral, for the reopened work.
        """
        tasks = await board(self._graph, ctx.deps.emitted)
        to_do = next((t for t in tasks if t.status == "to_do"), None)
        # After a deferral, the plan waits for the reopened work, which may change what is to do.
        deferred = ctx.deps.event is not None and ctx.deps.event.type == ESCALATION_DEFERRED
        if to_do is not None and not deferred and not any(t.assignee is not None for t in tasks):
            refusal = ASSIGN_FIRST.format(task_id=to_do.id)
            blocked = next((t for t in tasks if t.status == "blocked"), None)
            if blocked is None:
                raise ModelRetry(refusal)
            # Refused once only: waiting for a blocked task gets through on the second call.
            if ctx.retry == 0:
                raise ModelRetry(refusal + OR_WAIT.format(blocked_id=blocked.id))
        return ctx.deps.hand_on(Emitted(PLAN_COMPLETED))

    async def _unfinished(self, ctx: RunContext[RunWork], task_id: str) -> Task:
        task = await find_task(self._graph, task_id, ctx.deps.emitted)
        if task is None:
            raise ModelRetry(NO_TASK.format(task_id=task_id))
        if task.status == "done":
            raise ModelRetry(DONE.format(task_id=task_id))
        return task


async def reopen_plan(
    ctx: RunContext[RunWork],
    reason: Annotated[
        str,
        Field(
            description=(
                "What in the plan must change, and why: your next run changes it from this, and "
                "the escalation's asker waits for it."
            )
        ),
    ],
) -> str:
    """Reopens the plan to change it in your next run, and ends your run.

    It also tells the asker of the escalation your run is on to wait for it.
    """
    if not ctx.deps.on_escalation:
        raise ModelRetry(NOT_TO_REOPEN)
    return defer(ctx, Emitted(PLAN_REOPENED, payload={"reason": reason}), reason)
