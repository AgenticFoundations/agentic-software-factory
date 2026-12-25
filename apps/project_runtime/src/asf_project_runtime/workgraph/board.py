from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from pydantic import JsonValue

from asf_project_runtime.workgraph.base import Emitted, WorkGraph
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


@dataclass(frozen=True)
class _Change:
    type: str
    task: str
    payload: Mapping[str, JsonValue]
    # An assignment no run has taken up yet.
    queued: bool


async def board(graph: WorkGraph, pending: Sequence[Emitted] = ()) -> list[Task]:
    """The tasks not deleted, in the order they were created, each as its events left it.

    `pending` are a run's own events, which count before the run is saved.
    """
    changes = [
        _Change(e.type, e.task, e.payload, e.status == "queued")
        for e in await graph.find(types=TASK_EVENTS)
        if e.task is not None
    ]
    changes += [
        _Change(e.type, e.task, e.payload, queued=True)
        for e in pending
        if e.type in TASK_EVENTS and e.task is not None
    ]
    tasks: dict[str, Task] = {}
    for change in changes:
        if change.type == TASK_CREATED:
            tasks[change.task] = Task(change.task, "", "", [], [])
        if change.task not in tasks:
            continue
        if change.type == TASK_DELETED:
            del tasks[change.task]
        else:
            tasks[change.task] = _apply(tasks[change.task], change)
    return list(tasks.values())


async def find_task(graph: WorkGraph, task_id: str, pending: Sequence[Emitted] = ()) -> Task | None:
    return next((t for t in await board(graph, pending) if t.id == task_id), None)


def _apply(task: Task, change: _Change) -> Task:
    payload = change.payload
    if change.type in {TASK_CREATED, TASK_UPDATED}:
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
    if change.type == TASK_ASSIGNED:
        # In progress once the developer's run takes it up.
        status = "to_do" if change.queued else "in_progress"
        return replace(task, status=status, assignee=_text(payload, "assignee"))
    if change.type == TASK_BLOCKED:
        reason = _text(payload, "reason")
        return replace(task, status="blocked", assignee=None, blocked_reason=reason)
    if change.type == TASK_COMPLETED:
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
