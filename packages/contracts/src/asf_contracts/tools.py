from typing import Annotated, Literal

from pydantic import Field

# Must match the names the runtime's tool registry holds.
ToolName = Literal[
    "get_current_time",
    "record_requirements_draft",
    "finalize_requirements",
    "open_question",
    "list_open_questions",
    "resolve_question",
    "raise_escalation",
    "answer_escalation",
    "submit_design",
    "reopen_design",
    "record_no_change",
    "finalize_design",
    "approve_design",
    "request_design_changes",
    "list_tasks",
    "create_task",
    "update_task",
    "delete_task",
    "assign_task",
    "complete_plan",
    "reopen_plan",
    "submit_for_review",
    "block_task",
    "complete_task",
    "approve_task",
    "request_task_changes",
    "report_task_blocker",
]
GET_CURRENT_TIME: ToolName = "get_current_time"

ToolNames = Annotated[
    list[ToolName],
    Field(
        description="Single tools the agent may call, besides those its capabilities bring.",
        examples=[["get_current_time"]],
    ),
]
