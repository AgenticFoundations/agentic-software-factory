from collections.abc import Collection, Sequence
from datetime import datetime

from asf_project_runtime.workgraph.base import Event
from asf_project_runtime.workgraph.event_types import ESCALATION_RAISED


def is_due(event: Event, now: datetime) -> bool:
    return event.not_before is None or event.not_before <= now


def run_order(event: Event) -> tuple[int, int]:
    """Highest priority first, then the oldest."""
    return (event.priority or 0, event.id)


def pick(
    queued: Sequence[Event],
    *,
    running: Sequence[Event],
    waiting: Collection[str],
    now: datetime,
    slots: int,
) -> list[Event]:
    """The queued events to run in the free slots, in run order.

    An event waits while it isn't due, while its handler or its task has a run going, and while
    its handler waits for the answer to an escalation it raised; a waiting agent still takes the
    escalations raised to it, so two agents asking each other never deadlock.
    """
    busy_handlers = {event.handler for event in running}
    busy_tasks = {event.task for event in running if event.task is not None}
    picked: list[Event] = []
    for event in sorted(queued, key=run_order):
        if len(picked) >= slots:
            break
        if (
            not is_due(event, now)
            or event.handler in busy_handlers
            or event.task in busy_tasks
            or (event.handler in waiting and event.type != ESCALATION_RAISED)
        ):
            continue
        picked.append(event)
        busy_handlers.add(event.handler)
        if event.task is not None:
            busy_tasks.add(event.task)
    return picked
