from collections.abc import Sequence

from pydantic import JsonValue

from asf_project_runtime.run_work import ESCALATION_ADVICE, work_of
from asf_project_runtime.workgraph.base import Emitted, Event
from asf_project_runtime.workgraph.event_types import (
    ESCALATION_ANSWERED,
    ESCALATION_RAISED,
    REQUIREMENTS_FINALIZED,
    TASK_ARCHITECT_APPROVED,
    TASK_BLOCKED,
    TASK_WORK,
    WORK_STOPPED,
)

# `reason` and `answer` are shown to the user as written; what only agents need goes in `advice`
# (the waiter's next step) and `failure` (the last failure's wording).
STOPPED = "{agent} kept failing, so this work stopped after {attempts} tries."
NO_ANSWER = "Nobody could answer this question: {agent} kept failing on it."
UNCONFIRMED = "The draft wasn't confirmed in time, so the team started on it as written."
# Read by the manager, which decides what happens to a blocked task.
TASK_ADVICE = (
    "Don't assign the task again unchanged: split it into smaller tasks, or add to its "
    "description what would avoid this failure."
)


def finalize_draft(draft: Event, drafts_and_finals: Sequence[Event]) -> list[Emitted]:
    """Finalizes, as it is, a draft nobody confirmed in time.

    A newer draft or a finalize after it leaves it with no effect.
    """
    if any(other.id > draft.id for other in drafts_and_finals):
        return []
    return [Emitted(REQUIREMENTS_FINALIZED, payload={**draft.payload, "reason": UNCONFIRMED})]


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
    if work.type == ESCALATION_RAISED:
        payload = work.reply() | {
            "answer": NO_ANSWER.format(agent=agent),
            "advice": ESCALATION_ADVICE,
        }
        return [Emitted(ESCALATION_ANSWERED, task=event.task, payload=payload)]
    if event.task is not None and work.type in TASK_WORK:
        payload = _given_up(agent, reasons) | {"advice": TASK_ADVICE}
        return [Emitted(TASK_BLOCKED, task=event.task, payload=payload)]
    return record_given_up(event, agent, reasons)


def record_given_up(event: Event, agent: str, reasons: Sequence[str]) -> list[Emitted]:
    payload: dict[str, JsonValue] = {
        "event_id": event.id,
        "event_type": event.type,
        **_given_up(agent, reasons),
    }
    return [Emitted(WORK_STOPPED, task=event.task, payload=payload)]


def _given_up(agent: str, reasons: Sequence[str]) -> dict[str, JsonValue]:
    return {"reason": STOPPED.format(agent=agent, attempts=len(reasons)), "failure": reasons[-1]}
