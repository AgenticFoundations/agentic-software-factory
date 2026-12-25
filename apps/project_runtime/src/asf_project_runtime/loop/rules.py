from collections.abc import Sequence

from pydantic import JsonValue

from asf_project_runtime.run_work import work_of
from asf_project_runtime.workgraph.base import Emitted, Event
from asf_project_runtime.workgraph.event_types import (
    ESCALATION_ANSWERED,
    ESCALATION_RAISED,
    REQUIREMENTS_FINALIZED,
    RUN_GIVEN_UP,
    TASK_ARCHITECT_APPROVED,
    TASK_BLOCKED,
    TASK_WORK,
)

GAVE_UP = (
    "{agent} failed {attempts} times on {event_type}; what its next try would have been told: "
    "{reason}"
)
# Read by the manager, which decides what happens to a blocked task.
TASK_GIVEN_UP = (
    " Don't assign the task again unchanged: split it into smaller tasks, or add to its "
    "description what would avoid this failure."
)
NO_ANSWER = (
    "Nobody could answer your question: {agent}'s runs on it kept failing. Don't ask it again: "
    "decide from what you know, say in your result what you assumed, and end the run as your "
    "instructions say for the event you asked on (`asked_on` in the details)."
)


def finalize_draft(draft: Event, drafts_and_finals: Sequence[Event]) -> list[Emitted]:
    """Finalizes, as it is, a draft nobody confirmed in time.

    A newer draft or a finalize after it leaves it with no effect.
    """
    if any(other.id > draft.id for other in drafts_and_finals):
        return []
    return [Emitted(REQUIREMENTS_FINALIZED, payload={**draft.payload, "reason": "timeout"})]


def reuse_approval(ready: Event, approvals: Sequence[Event]) -> list[Emitted] | None:
    """The Architect's approval again, when it already approved this commit of the task.

    An approval holds for its commit, so the commit goes straight to QA. None when the Architect
    has to review it.
    """
    commit = ready.payload.get("commit")
    if commit is not None and any(
        approval.task == ready.task and approval.payload.get("commit") == commit
        for approval in approvals
    ):
        payload = {"commit": commit, "handed_in": dict(ready.payload)}
        return [Emitted(TASK_ARCHITECT_APPROVED, task=ready.task, payload=payload)]
    return None


def concerns_deleted_task(event: Event, deletions: Sequence[Event]) -> bool:
    return event.task is not None and any(deleted.task == event.task for deleted in deletions)


def give_up(event: Event, agent: str, reasons: Sequence[str]) -> list[Emitted]:
    """What ends an event whose runs keep failing, told to whoever waits on it.

    An escalation's asker gets an answer saying so, a task's work blocks the task for the manager,
    and anything else is a record.
    """
    work = work_of(event)
    if work.type == ESCALATION_RAISED and work.event_id is not None:
        payload: dict[str, JsonValue] = {
            "reply_to": work.event_id,
            "answer": NO_ANSWER.format(agent=agent),
            "asked_on": work.payload.get("asked_on"),
        }
        return [Emitted(ESCALATION_ANSWERED, task=event.task, payload=payload)]
    if event.task is not None and work.type in TASK_WORK:
        reason = _given_up_reason(event, agent, reasons) + TASK_GIVEN_UP
        return [Emitted(TASK_BLOCKED, task=event.task, payload={"reason": reason})]
    return record_given_up(event, agent, reasons)


def record_given_up(event: Event, agent: str, reasons: Sequence[str]) -> list[Emitted]:
    payload: dict[str, JsonValue] = {
        "event_id": event.id,
        "event_type": event.type,
        "reason": _given_up_reason(event, agent, reasons),
    }
    return [Emitted(RUN_GIVEN_UP, task=event.task, payload=payload)]


def _given_up_reason(event: Event, agent: str, reasons: Sequence[str]) -> str:
    return GAVE_UP.format(
        agent=agent, event_type=event.type, attempts=len(reasons), reason=reasons[-1]
    )
