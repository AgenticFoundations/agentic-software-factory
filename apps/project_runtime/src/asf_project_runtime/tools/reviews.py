from typing import Annotated

from pydantic import Field, JsonValue
from pydantic_ai import ModelRetry, RunContext

from asf_project_runtime.run_work import RunWork
from asf_project_runtime.tools.findings import Finding, blocking, suggestions_only
from asf_project_runtime.workgraph.base import Emitted, Event
from asf_project_runtime.workgraph.event_types import (
    TASK_ARCHITECT_APPROVED,
    TASK_ARCHITECT_CHANGES_REQUESTED,
    TASK_QA_APPROVED,
    TASK_QA_BLOCKED,
    TASK_QA_CHANGES_REQUESTED,
    TASK_READY_FOR_REVIEW,
)

# The change each review is on, and what approving or sending it back emits: the architect
# reviews first, then QA tests what it approved.
OUTCOMES = {
    TASK_READY_FOR_REVIEW: (TASK_ARCHITECT_APPROVED, TASK_ARCHITECT_CHANGES_REQUESTED),
    TASK_ARCHITECT_APPROVED: (TASK_QA_APPROVED, TASK_QA_CHANGES_REQUESTED),
}
NOT_REVIEWING = "Your run isn't on a change to review."
NOT_TESTING = "Only QA, testing a change the architect approved, reports a blocker."


async def approve_task(
    ctx: RunContext[RunWork],
    suggestions: Annotated[
        list[Finding], Field(description="The low findings, for the developer to take or leave.")
    ],
) -> str:
    """Approves the change under review and ends your run."""
    review = _review(ctx)
    payload: dict[str, JsonValue] = {
        "suggestions": suggestions_only(suggestions, send_back="request_task_changes")
    }
    approved, _ = OUTCOMES[review.type]
    return ctx.deps.hand_on(Emitted(approved, task=review.task, payload=payload))


async def request_task_changes(
    ctx: RunContext[RunWork],
    findings: Annotated[list[Finding], Field(description="Every finding, most severe first.")],
) -> str:
    """Sends the change back to its developer with what must change, and ends your run."""
    review = _review(ctx)
    payload: dict[str, JsonValue] = {"findings": blocking(findings, approve="approve_task")}
    _, changes_requested = OUTCOMES[review.type]
    return ctx.deps.hand_on(Emitted(changes_requested, task=review.task, payload=payload))


async def report_task_blocker(
    ctx: RunContext[RunWork],
    reason: Annotated[
        str,
        Field(
            description="What stops the test from outside the change, such as a missing service."
        ),
    ],
) -> str:
    """Tells the task's developer the change can't be tested, and why, and ends your run."""
    review = _review(ctx)
    if review.type != TASK_ARCHITECT_APPROVED:
        raise ModelRetry(NOT_TESTING)
    payload: dict[str, JsonValue] = {"reason": reason}
    return ctx.deps.hand_on(Emitted(TASK_QA_BLOCKED, task=review.task, payload=payload))


def _review(ctx: RunContext[RunWork]) -> Event:
    event = ctx.deps.event
    if event is None or event.type not in OUTCOMES:
        raise ModelRetry(NOT_REVIEWING)
    return event
