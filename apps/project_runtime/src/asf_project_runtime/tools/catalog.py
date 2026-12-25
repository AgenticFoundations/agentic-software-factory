from collections.abc import Callable
from datetime import timedelta
from typing import Any

from asf_contracts.tools import GET_CURRENT_TIME, ToolName
from pydantic_ai.toolsets import FunctionToolset

from asf_project_runtime.run_work import RunWork
from asf_project_runtime.tools import design, development, escalations, reviews
from asf_project_runtime.tools.clock import get_current_time
from asf_project_runtime.tools.planning import PlanningTools, reopen_plan
from asf_project_runtime.tools.questions import QuestionTools
from asf_project_runtime.tools.requirements import RequirementsTools
from asf_project_runtime.tools.tool_registry import ToolRegistry
from asf_project_runtime.workgraph.base import WorkGraph


def project_tools(graph: WorkGraph, draft_timeout: Callable[[], timedelta]) -> ToolRegistry:
    requirements = RequirementsTools(draft_timeout)
    questions = QuestionTools(graph)
    planning = PlanningTools(graph)
    development_tools = development.DevelopmentTools(graph)
    design_tools = design.DesignTools(graph)
    functions: dict[ToolName, Callable[..., Any]] = {
        GET_CURRENT_TIME: get_current_time,
        "record_requirements_draft": requirements.record_requirements_draft,
        "finalize_requirements": requirements.finalize_requirements,
        "open_question": questions.open_question,
        "list_open_questions": questions.list_open_questions,
        "resolve_question": questions.resolve_question,
        "raise_escalation": escalations.raise_escalation,
        "answer_escalation": escalations.answer_escalation,
        "submit_design": design_tools.submit_design,
        "reopen_design": design.reopen_design,
        "record_no_change": design.record_no_change,
        "finalize_design": design.finalize_design,
        "approve_design": design.approve_design,
        "request_design_changes": design.request_design_changes,
        "list_tasks": planning.list_tasks,
        "create_task": planning.create_task,
        "update_task": planning.update_task,
        "delete_task": planning.delete_task,
        "assign_task": planning.assign_task,
        "complete_plan": planning.complete_plan,
        "reopen_plan": reopen_plan,
        "submit_for_review": development_tools.submit_for_review,
        "block_task": development.block_task,
        "complete_task": development_tools.complete_task,
        "approve_task": reviews.approve_task,
        "request_task_changes": reviews.request_task_changes,
        "report_task_blocker": reviews.report_task_blocker,
    }
    registry = ToolRegistry()
    for name, function in functions.items():
        registry.register(name, lambda function=function: FunctionToolset[RunWork]([function]))
    return registry
