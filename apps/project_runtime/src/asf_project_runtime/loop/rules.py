from collections.abc import Sequence

from asf_project_runtime.workgraph.base import Emitted, Event
from asf_project_runtime.workgraph.event_types import (
    REQUIREMENTS_FINALIZED,
    TASK_ARCHITECT_APPROVED,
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
