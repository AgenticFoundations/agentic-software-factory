from collections.abc import Sequence

from asf_project_runtime.loop.handler import Emitted
from asf_project_runtime.workgraph.base import Event

DRAFTED = "pm.requirements.drafted"
FINALIZED = "pm.requirements.finalized"
READY_FOR_REVIEW = "developer.task.ready_for_review"
ARCHITECT_APPROVED = "architect.task.approved"
TASK_DELETED = "manager.task.deleted"


def finalize_draft(draft: Event, drafts_and_finals: Sequence[Event]) -> list[Emitted]:
    """Finalizes, as it is, a draft nobody confirmed in time.

    A newer draft or a finalize after it leaves it with no effect.
    """
    if any(other.id > draft.id for other in drafts_and_finals):
        return []
    return [Emitted(FINALIZED, payload={**draft.payload, "reason": "timeout"})]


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
        return [Emitted(ARCHITECT_APPROVED, task=ready.task, payload={"commit": commit})]
    return None


def is_stale(event: Event, deletions: Sequence[Event]) -> bool:
    """An event about a deleted task is done with no effect."""
    return event.task is not None and any(deleted.task == event.task for deleted in deletions)
