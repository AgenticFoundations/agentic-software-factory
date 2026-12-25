from collections.abc import Sequence

from pydantic import JsonValue

from asf_project_runtime.run_work import work_of
from asf_project_runtime.workgraph.base import Emitted, Event
from asf_project_runtime.workgraph.event_types import (
    ESCALATION_ANSWERED,
    ESCALATION_RAISED,
    REQUIREMENTS_FINALIZED,
    RUN_FAILED,
    TASK_ARCHITECT_APPROVED,
    TASK_BLOCKED,
    TASK_WORK,
)

GAVE_UP = "Its run failed {attempts} times; the last time: {reason}"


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


def give_up(event: Event, attempts: int, reason: str) -> list[Emitted]:
    """What ends an event whose run keeps failing, told to whoever waits on it.

    An escalation's asker gets an answer saying so, a task's work blocks the task for the manager,
    and anything else is a record.
    """
    why = GAVE_UP.format(attempts=attempts, reason=reason)
    if event.type == ESCALATION_RAISED:
        payload: dict[str, JsonValue] = {
            "reply_to": event.id,
            "answer": f"No answer. {why}",
            "asked_on": event.payload.get("asked_on"),
        }
        return [Emitted(ESCALATION_ANSWERED, task=event.task, payload=payload)]
    if event.task is not None and work_of(event).type in TASK_WORK:
        return [Emitted(TASK_BLOCKED, task=event.task, payload={"reason": why})]
    return [
        Emitted(
            RUN_FAILED,
            task=event.task,
            payload={"event_id": event.id, "event_type": event.type, "reason": why},
        )
    ]
