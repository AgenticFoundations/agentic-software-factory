from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol

from pydantic import JsonValue

EventStatus = Literal["queued", "running", "done"]
# The name events carry for the work loop itself, as their emitter or handler.
SUPERVISOR = "supervisor"


@dataclass(frozen=True)
class Emitted:
    """An event as a run emits it, before the work loop routes it to its handler."""

    type: str
    task: str | None = None
    payload: Mapping[str, JsonValue] = field(default_factory=dict[str, JsonValue])
    not_before: datetime | None = None


@dataclass(frozen=True)
class NewEvent:
    type: str
    # The agent whose run emitted it, or `user` or `supervisor`.
    emitted_by: str
    # The agent, or `supervisor`, that handles it; a record nobody acts on has none and is stored
    # as done.
    handler: str | None = None
    # Lower runs first.
    priority: int | None = None
    task: str | None = None
    payload: Mapping[str, JsonValue] = field(default_factory=dict[str, JsonValue])
    not_before: datetime | None = None


@dataclass(frozen=True)
class Event:
    # Ascending in the order events were appended.
    id: int
    type: str
    status: EventStatus
    emitted_by: str
    handler: str | None
    priority: int | None
    task: str | None
    payload: Mapping[str, JsonValue]
    not_before: datetime | None
    created_at: datetime


class WorkGraph(Protocol):
    """The project's append-only events: only status, and `not_before` on requeue, change."""

    async def append(
        self, events: Sequence[NewEvent], *, handled: int | None = None
    ) -> list[Event]:
        """Adds the events and, in the same transaction, marks `handled` done."""
        ...

    async def start(self, event_id: int) -> None: ...

    async def requeue(self, event_id: int, not_before: datetime | None) -> None:
        """Puts a running event back in the queue, due again at `not_before`.

        An event no longer running stays as it is: the run's outcome may have landed first.
        """
        ...

    async def find(
        self, *, status: EventStatus | None = None, types: Collection[str] | None = None
    ) -> list[Event]:
        """Events matching every filter given, oldest first."""
        ...

    async def page(self, limit: int, cursor: str | None) -> tuple[list[Event], str | None]:
        """Events newest first after `cursor`, and the next page's opaque cursor (`None` if last).

        A cursor it didn't issue raises `InvalidCursorError`.
        """
        ...
