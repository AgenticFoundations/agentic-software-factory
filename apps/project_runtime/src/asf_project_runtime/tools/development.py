from typing import Annotated

from pydantic import BaseModel, Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.run_work import RunWork
from asf_project_runtime.workgraph.base import Emitted, Event, WorkGraph
from asf_project_runtime.workgraph.event_types import (
    TASK_ARCHITECT_APPROVED,
    TASK_BLOCKED,
    TASK_COMPLETED,
    TASK_QA_APPROVED,
    TASK_READY_FOR_REVIEW,
)

NOT_ON_TASK = "Your run isn't on a task; only a run on one hands work on with this tool."
NOT_APPROVED = "Only a run on `qa.task.approved` completes a task; hand the work in for review."
APPROVALS_DIFFER = (
    "The architect didn't approve the commit QA approved; hand that commit in for review again "
    "with `submit_for_review`."
)


class Check(BaseModel):
    command: str = Field(description="The command, as you ran it.")
    passed: bool = Field(description="Whether it passed on the commit you hand in.")


async def submit_for_review(
    ctx: RunContext[RunWork],
    summary: Annotated[str, Field(description="What the change does, and how, for a reviewer.")],
    requirement_ids: Annotated[
        list[str], Field(description="The ids of the requirements the change meets.")
    ],
    checks: Annotated[list[Check], Field(description="Every check you ran last, with its result.")],
) -> str:
    """Hands the task's committed work to the architect's review and ends your run."""
    payload: dict[str, JsonValue] = {
        "summary": summary,
        "requirement_ids": list(requirement_ids),
        "checks": [check.model_dump() for check in checks],
    }
    return ctx.deps.hand_on(Emitted(TASK_READY_FOR_REVIEW, task=_task(ctx), payload=payload))


async def block_task(
    ctx: RunContext[RunWork],
    reason: Annotated[
        str, Field(description="What stops the task, and what would have to change first.")
    ],
) -> str:
    """Hands the task back to the manager as blocked, keeping its work, and ends your run."""
    payload: dict[str, JsonValue] = {"reason": reason}
    return ctx.deps.hand_on(Emitted(TASK_BLOCKED, task=_task(ctx), payload=payload))


class CompletionTools:
    def __init__(self, graph: WorkGraph) -> None:
        self._graph = graph

    async def complete_task(self, ctx: RunContext[RunWork]) -> str:
        """Merges the commit both reviewers approved into main, and ends your run.

        Make no commits first: the approved commit is the one merged.
        """
        approval = ctx.deps.event
        if approval is None or approval.type != TASK_QA_APPROVED:
            raise ModelRetry(NOT_APPROVED)
        if not _approved_by_architect(
            approval, await self._graph.find(types=[TASK_ARCHITECT_APPROVED])
        ):
            raise ModelRetry(APPROVALS_DIFFER)
        payload: dict[str, JsonValue] = {"approved": approval.payload.get("commit")}
        return ctx.deps.hand_on(Emitted(TASK_COMPLETED, task=approval.task, payload=payload))


def _approved_by_architect(approval: Event, architect_approvals: list[Event]) -> bool:
    commit = approval.payload.get("commit")
    return commit is not None and any(
        a.task == approval.task and a.payload.get("commit") == commit for a in architect_approvals
    )


def _task(ctx: RunContext[RunWork]) -> str:
    event = ctx.deps.event
    if event is None or event.task is None:
        raise ModelRetry(NOT_ON_TASK)
    return event.task
