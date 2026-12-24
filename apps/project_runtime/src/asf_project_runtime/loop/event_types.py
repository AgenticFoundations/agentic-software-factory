HALT_REQUESTED = "user.project.halt_requested"
RESUME_REQUESTED = "user.project.resume_requested"
REQUIREMENTS_DRAFTED = "pm.requirements.drafted"
REQUIREMENTS_FINALIZED = "pm.requirements.finalized"
TASK_ASSIGNED = "manager.task.assigned"
TASK_DELETED = "manager.task.deleted"
TASK_READY_FOR_REVIEW = "developer.task.ready_for_review"
TASK_ARCHITECT_APPROVED = "architect.task.approved"
ESCALATION_RAISED = "any.escalation.raised"
ESCALATION_ANSWERED = "any.escalation.answered"
ESCALATION_DEFERRED = "any.escalation.deferred"

# The events the supervisor's own rules handle.
SUPERVISOR_HANDLED = frozenset({HALT_REQUESTED, RESUME_REQUESTED, REQUIREMENTS_DRAFTED})
# Every event the code names; the catalog must define them all.
NAMED = frozenset(
    {
        *SUPERVISOR_HANDLED,
        REQUIREMENTS_FINALIZED,
        TASK_ASSIGNED,
        TASK_DELETED,
        TASK_READY_FOR_REVIEW,
        TASK_ARCHITECT_APPROVED,
        ESCALATION_RAISED,
        ESCALATION_ANSWERED,
        ESCALATION_DEFERRED,
    }
)
