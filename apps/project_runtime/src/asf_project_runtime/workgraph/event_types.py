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
DESIGN_REOPENED = "architect.design.reopened"
PLAN_REOPENED = "manager.plan.reopened"
ARCHITECTURE_REVIEW_DUE = "schedule.architecture.review_due"
ARCHITECTURE_REVIEW_NO_CHANGE = "architect.review.no_change"
TASK_CREATED = "manager.task.created"
TASK_UPDATED = "manager.task.updated"
TASK_DELETED = "manager.task.deleted"
TASK_ASSIGNED = "manager.task.assigned"
TASK_READY_FOR_REVIEW = "developer.task.ready_for_review"
TASK_ARCHITECT_CHANGES_REQUESTED = "architect.task.changes_requested"
TASK_ARCHITECT_APPROVED = "architect.task.approved"
TASK_QA_CHANGES_REQUESTED = "qa.task.changes_requested"
TASK_QA_APPROVED = "qa.task.approved"
TASK_QA_BLOCKED = "qa.task.blocked"
TASK_COMPLETED = "developer.task.completed"
TASK_BLOCKED = "developer.task.blocked"
PLAN_COMPLETED = "manager.plan.completed"
RUN_GIVEN_UP = "supervisor.run.given_up"
ESCALATION_RAISED = "any.escalation.raised"
ESCALATION_ANSWERED = "any.escalation.answered"
ESCALATION_DEFERRED = "any.escalation.deferred"

# The work on a task its developer and reviewers do between its assignment and its end.
TASK_WORK = (
    TASK_ASSIGNED,
    TASK_READY_FOR_REVIEW,
    TASK_ARCHITECT_CHANGES_REQUESTED,
    TASK_ARCHITECT_APPROVED,
    TASK_QA_CHANGES_REQUESTED,
    TASK_QA_APPROVED,
    TASK_QA_BLOCKED,
)
TASK_EVENTS = (
    TASK_CREATED,
    TASK_UPDATED,
    TASK_DELETED,
    *TASK_WORK,
    TASK_BLOCKED,
    TASK_COMPLETED,
)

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
        DESIGN_REOPENED,
        PLAN_REOPENED,
        ARCHITECTURE_REVIEW_DUE,
        ARCHITECTURE_REVIEW_NO_CHANGE,
        *TASK_EVENTS,
        PLAN_COMPLETED,
        RUN_GIVEN_UP,
        ESCALATION_RAISED,
        ESCALATION_ANSWERED,
        ESCALATION_DEFERRED,
    }
)
