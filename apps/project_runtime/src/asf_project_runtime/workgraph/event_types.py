HALT_REQUESTED = "user.project.halt_requested"
RESUME_REQUESTED = "user.project.resume_requested"
REQUIREMENTS_DRAFTED = "pm.requirements.drafted"
REQUIREMENTS_FINALIZED = "pm.requirements.finalized"
QUESTION_OPENED = "pm.question.opened"
QUESTION_RESOLVED = "pm.question.resolved"
DESIGN_DRAFTED = "architect.design.drafted"
DESIGN_CHANGES_REQUESTED = "challenger.design.changes_requested"
DESIGN_APPROVED = "challenger.design.approved"
DESIGN_FINALIZED = "architect.design.finalized"
TASK_ASSIGNED = "manager.task.assigned"
TASK_DELETED = "manager.task.deleted"
TASK_READY_FOR_REVIEW = "developer.task.ready_for_review"
TASK_ARCHITECT_APPROVED = "architect.task.approved"
ESCALATION_RAISED = "any.escalation.raised"
ESCALATION_ANSWERED = "any.escalation.answered"
ESCALATION_DEFERRED = "any.escalation.deferred"

# The catalog must define every event the code names.
NAMED_EVENTS = frozenset(
    {
        HALT_REQUESTED,
        RESUME_REQUESTED,
        REQUIREMENTS_DRAFTED,
        REQUIREMENTS_FINALIZED,
        QUESTION_OPENED,
        QUESTION_RESOLVED,
        DESIGN_DRAFTED,
        DESIGN_CHANGES_REQUESTED,
        DESIGN_APPROVED,
        DESIGN_FINALIZED,
        TASK_ASSIGNED,
        TASK_DELETED,
        TASK_READY_FOR_REVIEW,
        TASK_ARCHITECT_APPROVED,
        ESCALATION_RAISED,
        ESCALATION_ANSWERED,
        ESCALATION_DEFERRED,
    }
)
