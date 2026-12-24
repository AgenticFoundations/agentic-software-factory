import asyncio
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import structlog

from asf_project_runtime.loop.catalog import Agent, AgentInPayload, EventCatalog, Route
from asf_project_runtime.loop.errors import InvalidOutcomeError
from asf_project_runtime.loop.handler import Emitted, Handler
from asf_project_runtime.loop.pick import is_due, pick, run_order
from asf_project_runtime.loop.rules import (
    ARCHITECT_APPROVED,
    DRAFTED,
    FINALIZED,
    READY_FOR_REVIEW,
    TASK_DELETED,
    finalize_draft,
    is_stale,
    reuse_approval,
)
from asf_project_runtime.workgraph.base import Event, NewEvent, WorkGraph

log = structlog.stdlib.get_logger(__name__)

SUPERVISOR = "supervisor"
USER = "user"
STOP = "user.project.stop_requested"
RESUME = "user.project.resume_requested"
ASSIGNED = "manager.task.assigned"
RAISED = "any.escalation.raised"
ANSWERED = "any.escalation.answered"
DEFERRED = "any.escalation.deferred"
# The events a supervisor rule handles.
SUPERVISED = frozenset({STOP, RESUME, DRAFTED})
CATALOG_MISMATCH = "the catalog's supervisor events must be {events}"
# A failed run's event, or a failed pass of the loop, is tried again after this long.
RETRY_DELAY = timedelta(minutes=1)


def now_utc() -> datetime:
    return datetime.now(UTC)


class Supervisor:
    """The work loop: picks the next event and has its handler run it.

    It only schedules; deciding what to do about an event is its handler's work.
    """

    def __init__(
        self,
        graph: WorkGraph,
        catalog: EventCatalog,
        handlers: Mapping[str, Handler],
        *,
        max_runs: int,
        clock: Callable[[], datetime] = now_utc,
    ) -> None:
        supervised = {name for name, spec in catalog.events.items() if spec.handler == SUPERVISOR}
        if supervised != SUPERVISED:
            raise ValueError(CATALOG_MISMATCH.format(events=sorted(SUPERVISED)))
        self._graph = graph
        self._catalog = catalog
        self._handlers = handlers
        self._max_runs = max_runs
        self._clock = clock
        self._runs: dict[int, tuple[Event, asyncio.Task[None]]] = {}
        self._wake = asyncio.Event()
        # Appends one at a time, so schedules count every event once.
        self._emitting = asyncio.Lock()
        self._paused = False

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        await self._recover()
        loop = asyncio.create_task(self._loop())
        try:
            yield
        finally:
            loop.cancel()
            tasks = [task for _, task in self._runs.values()]
            for task in tasks:
                task.cancel()
            await asyncio.gather(loop, *tasks, return_exceptions=True)

    async def halt(self) -> None:
        await self.emit([Emitted(STOP)], USER)

    async def resume(self) -> None:
        await self.emit([Emitted(RESUME)], USER)

    async def emit(
        self, emitted: Sequence[Emitted], emitted_by: str, *, finishing: Event | None = None
    ) -> list[Event]:
        """Appends the events, with any schedule they complete.

        `finishing` is marked done in the same append.
        """
        async with self._emitting:
            events = [await self._new_event(event, emitted_by) for event in emitted]
            events += [
                await self._new_event(event, SUPERVISOR) for event in await self._due(emitted)
            ]
            appended = await self._graph.append(
                events, finishing=None if finishing is None else finishing.id
            )
        self._wake.set()
        return appended

    async def _recover(self) -> None:
        # Runs are all or nothing: one the runtime didn't finish runs again from the start.
        for event in await self._graph.find(status="running"):
            await self._graph.requeue(event.id, None)
        handled = await self._graph.find(status="done", types=[STOP, RESUME])
        self._paused = bool(handled) and handled[-1].type == STOP

    async def _loop(self) -> None:
        while True:
            self._wake.clear()
            try:
                delay = await self._dispatch()
            except Exception:
                log.exception("dispatch_failed", log_id="5c81e0")
                delay = RETRY_DELAY.total_seconds()
            with suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), delay)

    async def _dispatch(self) -> float | None:
        """Starts what can run now; the seconds until the next event comes due, if any."""
        now = self._clock()
        queued = await self._graph.find(status="queued")
        for event in sorted(queued, key=run_order):
            # Paused, only stop and resume go on.
            if (
                event.handler == SUPERVISOR
                and is_due(event, now)
                and (not self._paused or event.type in {STOP, RESUME})
            ):
                await self._supervise(event)
        free = self._max_runs - len(self._runs)
        if not self._paused and free > 0:
            startable = [event for event in queued if event.handler in self._handlers]
            running = [event for event, _ in self._runs.values()]
            waiting = await self._waiting()
            for event in pick(startable, running=running, waiting=waiting, now=now, slots=free):
                await self._start(event)
        upcoming = [e.not_before for e in queued if e.not_before is not None and e.not_before > now]
        return (min(upcoming) - now).total_seconds() if upcoming else None

    async def _supervise(self, event: Event) -> None:
        outcome: list[Emitted] = []
        if event.type == STOP:
            self._paused = True
            for _, task in self._runs.values():
                task.cancel()
        elif event.type == RESUME:
            self._paused = False
        else:
            outcome = finalize_draft(event, await self._graph.find(types=[DRAFTED, FINALIZED]))
        await self.emit(outcome, SUPERVISOR, finishing=event)

    async def _start(self, event: Event) -> None:
        name = event.handler or ""
        await self._graph.start(event.id)
        self._runs[event.id] = (event, asyncio.create_task(self._run(event, name)))

    async def _run(self, event: Event, name: str) -> None:
        with structlog.contextvars.bound_contextvars(run_id=uuid4().hex, event_id=event.id):
            try:
                shortcut = await self._shortcut(event)
                if shortcut is not None:
                    await self.emit(shortcut, SUPERVISOR, finishing=event)
                else:
                    outcome = await self._handlers[name].handle(event)
                    self._check(outcome)
                    await self.emit(outcome, name, finishing=event)
            except asyncio.CancelledError:
                await self._graph.requeue(event.id, None)
                raise
            except Exception:
                log.exception("run_failed", log_id="a4d93b", handler=name, event_type=event.type)
                await self._graph.requeue(event.id, self._clock() + RETRY_DELAY)
            finally:
                del self._runs[event.id]
                self._wake.set()

    async def _shortcut(self, event: Event) -> list[Emitted] | None:
        """What the supervisor does instead of the handler's run; None when the run goes on."""
        if is_stale(event, await self._graph.find(types=[TASK_DELETED])):
            return []
        if event.type == READY_FOR_REVIEW:
            return reuse_approval(event, await self._graph.find(types=[ARCHITECT_APPROVED]))
        return None

    def _check(self, outcome: Sequence[Emitted]) -> None:
        handled: list[str] = []
        for event in outcome:
            spec = self._catalog.events.get(event.type)
            if spec is None:
                raise InvalidOutcomeError
            if spec.handler is not None:
                handled.append(event.type)
        if len(handled) == 1:
            return
        # A deferral comes with the deferring agent's own reopened work.
        if len(handled) == 2 and DEFERRED in handled:
            other = handled[0] if handled[1] == DEFERRED else handled[1]
            if self._catalog.events[other].reopens:
                return
        raise InvalidOutcomeError

    async def _waiting(self) -> set[str]:
        """The agents waiting for the answer to an escalation they raised."""
        replies = await self._graph.find(types=[ANSWERED, DEFERRED])
        replied = [reply.payload.get("reply_to") for reply in replies]
        return {e.emitted_by for e in await self._graph.find(types=[RAISED]) if e.id not in replied}

    async def _due(self, emitted: Sequence[Emitted]) -> list[Emitted]:
        """The scheduled events these complete."""
        due: list[Emitted] = []
        for schedule in self._catalog.schedules:
            added = sum(event.type == schedule.of for event in emitted)
            if added:
                before = len(await self._graph.find(types=[schedule.of]))
                if (before + added) // schedule.every > before // schedule.every:
                    due.append(Emitted(schedule.append))
        return due

    async def _new_event(self, event: Emitted, emitted_by: str) -> NewEvent:
        spec = self._catalog.events.get(event.type)
        if spec is None:
            raise InvalidOutcomeError
        return NewEvent(
            type=event.type,
            emitted_by=emitted_by,
            handler=await self._route(event, spec.handler),
            priority=spec.priority,
            task=event.task,
            payload=event.payload,
            not_before=event.not_before,
        )

    async def _route(self, event: Emitted, route: Route | None) -> str | None:
        match route:
            case None:
                return None
            case "supervisor":
                return SUPERVISOR
            case Agent(agent=agent):
                return agent
            case AgentInPayload(agent_in=field):
                name = event.payload.get(field)
            case "asker":
                asked = event.payload.get("reply_to")
                raised = [e for e in await self._graph.find(types=[RAISED]) if e.id == asked]
                name = raised[0].emitted_by if raised else None
            case "task_owner":
                assigned = [
                    e for e in await self._graph.find(types=[ASSIGNED]) if e.task == event.task
                ]
                name = assigned[-1].payload.get("assignee") if assigned else None
        if not isinstance(name, str):
            raise InvalidOutcomeError
        return name
