from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Literal

from pydantic import JsonValue

from asf_project_runtime.workgraph.base import Event, WorkGraph
from asf_project_runtime.workgraph.event_types import (
    TASK_ASSIGNED,
    TASK_BLOCKED,
    TASK_COMPLETED,
    TASK_CREATED,
    TASK_DELETED,
    TASK_EVENTS,
    TASK_UPDATED,
)

TaskStatus = Literal["to_do", "in_progress", "blocked", "done"]


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    description: str
    acceptance_criteria: list[str]
    requirement_ids: list[str]
    status: TaskStatus = "to_do"
    # The developer holding it; none once it is blocked or done.
    assignee: str | None = None
    blocked_reason: str | None = None


async def board(graph: WorkGraph) -> list[Task]:
    """The tasks not deleted, in the order they were created, each as its events left it."""
    tasks: dict[str, Task] = {}
    for event in await graph.find(types=TASK_EVENTS):
        if event.task is None:
            continue
        if event.type == TASK_CREATED:
            tasks[event.task] = Task(event.task, "", "", [], [])
        if event.task not in tasks:
            continue
        if event.type == TASK_DELETED:
            del tasks[event.task]
        else:
            tasks[event.task] = _apply(tasks[event.task], event)
    return list(tasks.values())


def _apply(task: Task, event: Event) -> Task:
    payload = event.payload
    if event.type in {TASK_CREATED, TASK_UPDATED}:
        # A blocked task goes back to to do once the plan changed what blocked it.
        status = "to_do" if task.status == "blocked" else task.status
        return replace(
            task,
            title=_text(payload, "title") or task.title,
            description=_text(payload, "description") or task.description,
            acceptance_criteria=_texts(payload, "acceptance_criteria", task.acceptance_criteria),
            requirement_ids=_texts(payload, "requirement_ids", task.requirement_ids),
            status=status,
            blocked_reason=None,
        )
    if event.type == TASK_ASSIGNED:
        # In progress once the developer's run takes it up.
        status = "to_do" if event.status == "queued" else "in_progress"
        return replace(task, status=status, assignee=_text(payload, "assignee"))
    if event.type == TASK_BLOCKED:
        reason = _text(payload, "reason")
        return replace(task, status="blocked", assignee=None, blocked_reason=reason)
    if event.type == TASK_COMPLETED:
        return replace(task, status="done", assignee=None)
    return replace(task, status="in_progress")


def _text(payload: Mapping[str, JsonValue], name: str) -> str | None:
    value = payload.get(name)
    return value if isinstance(value, str) else None


def _texts(payload: Mapping[str, JsonValue], name: str, current: list[str]) -> list[str]:
    value = payload.get(name)
    if not isinstance(value, list):
        return current
    return [item for item in value if isinstance(item, str)]
