from typing import Annotated

from pydantic import BaseModel, Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.run_work import RunWork
from asf_project_runtime.workgraph.base import Emitted, Event, WorkGraph
from asf_project_runtime.workgraph.event_types import (
    TASK_ARCHITECT_APPROVED,
    TASK_ASSIGNED,
    TASK_BLOCKED,
    TASK_COMPLETED,
    TASK_QA_APPROVED,
    TASK_READY_FOR_REVIEW,
)

NOT_ON_TASK = "Your run isn't on a task; end it as your instructions say for its event."
# A review that keeps finding something never ends on its own.
MAX_TASK_ROUNDS = 5
TASK_ROUNDS_USED_UP = (
    "This task went to review {rounds} times since it was assigned, so it goes to review no more: "
    "end the run with `block_task`, saying the review rounds ran out and giving the findings "
    "still open, so the manager splits the task or adds to its description what would settle "
    "them."
)
NOT_APPROVED = (
    "Only a run on `qa.task.approved` completes a task; hand the work in for review with "
    "`submit_for_review`."
)
APPROVALS_DIFFER = (
    "The architect didn't approve the commit QA approved; hand that commit in for review again "
    "with `submit_for_review`."
)
NO_CODE = "Your run has no working copy of the project's code to merge from."
CHANGED_AFTER_APPROVAL = (
    "Your working copy's HEAD isn't the approved commit, so it isn't what was reviewed: hand "
    "your new commits in with `submit_for_review`, or to complete the task as approved, run "
    "`git reset --hard {commit}` first."
)
BEHIND_MAIN = (
    "Main moved on since this task started: merge `origin/main` into your work, resolve any "
    "conflicts, run the checks, commit, and hand it in again with `submit_for_review`."
)


class Check(BaseModel):
    command: str = Field(description="The command, as you ran it.")
    passed: bool = Field(description="Whether it passed on the commit you hand in.")


async def block_task(
    ctx: RunContext[RunWork],
    reason: Annotated[
        str, Field(description="What stops the task, and what would have to change first.")
    ],
) -> str:
    """Hands the task back to the manager as blocked, keeping its work, and ends your run."""
    payload: dict[str, JsonValue] = {"reason": reason}
    return ctx.deps.hand_on(Emitted(TASK_BLOCKED, task=_task(ctx), payload=payload))


class DevelopmentTools:
    def __init__(self, graph: WorkGraph) -> None:
        self._graph = graph

    async def submit_for_review(
        self,
        ctx: RunContext[RunWork],
        summary: Annotated[
            str, Field(description="What the change does, and how, for a reviewer.")
        ],
        requirement_ids: Annotated[
            list[str], Field(description="The ids of the requirements the change meets.")
        ],
        checks: Annotated[
            list[Check],
            Field(description="Every check you ran after your last edit, with its result."),
        ],
        response: Annotated[
            str | None,
            Field(description="On work sent back: what you did about each finding, or why not."),
        ] = None,
    ) -> str:
        """Hands the task's committed work to the architect's review and ends your run."""
        task = _task(ctx)
        rounds = await self._hand_ins_since_assigned(task)
        if rounds >= MAX_TASK_ROUNDS:
            raise ModelRetry(TASK_ROUNDS_USED_UP.format(rounds=rounds))
        payload: dict[str, JsonValue] = {
            "summary": summary,
            "requirement_ids": list(requirement_ids),
            "checks": [check.model_dump() for check in checks],
            "response": response,
        }
        return ctx.deps.hand_on(Emitted(TASK_READY_FOR_REVIEW, task=task, payload=payload))

    async def complete_task(self, ctx: RunContext[RunWork]) -> str:
        """Merges the commit both reviewers approved into main, and ends your run.

        Make no commits first: the approved commit is the one merged.
        """
        work = ctx.deps.work
        if work is None or work.type != TASK_QA_APPROVED:
            raise ModelRetry(NOT_APPROVED)
        commit = work.payload.get("commit")
        architect = await self._graph.find(types=[TASK_ARCHITECT_APPROVED])
        if not isinstance(commit, str) or not _approved_by_architect(work.task, commit, architect):
            raise ModelRetry(APPROVALS_DIFFER)
        if ctx.deps.check_merge is None:
            raise ModelRetry(NO_CODE)
        match await ctx.deps.check_merge(commit):
            case "changed_after_approval":
                raise ModelRetry(CHANGED_AFTER_APPROVAL.format(commit=commit))
            case "behind_main":
                raise ModelRetry(BEHIND_MAIN)
            case "mergeable":
                completed = Emitted(TASK_COMPLETED, task=work.task)
                return ctx.deps.hand_on(completed, to_merge=commit)

    async def _hand_ins_since_assigned(self, task: str) -> int:
        events = await self._graph.find(types=[TASK_READY_FOR_REVIEW, TASK_ASSIGNED])
        ours = [e for e in events if e.task == task]
        last = max((e.id for e in ours if e.type == TASK_ASSIGNED), default=0)
        return sum(e.type == TASK_READY_FOR_REVIEW and e.id > last for e in ours)


def _approved_by_architect(task: str | None, commit: str, architect_approvals: list[Event]) -> bool:
    return any(a.task == task and a.payload.get("commit") == commit for a in architect_approvals)


def _task(ctx: RunContext[RunWork]) -> str:
    work = ctx.deps.work
    if work is None or work.task is None:
        raise ModelRetry(NOT_ON_TASK)
    return work.task
