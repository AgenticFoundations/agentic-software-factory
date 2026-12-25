import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import structlog
from asf_http.problems import ServiceError

from asf_project_runtime.loop.catalog import AgentFromPayload, EventCatalog, NamedAgent, Route
from asf_project_runtime.loop.errors import InvalidOutcomeError
from asf_project_runtime.loop.handler import SUPERVISOR, AgentFaultError, Handler, Team
from asf_project_runtime.loop.pick import is_due, pick, run_order
from asf_project_runtime.loop.rules import (
    concerns_deleted_task,
    finalize_draft,
    give_up,
    record_given_up,
    reuse_approval,
)
from asf_project_runtime.run_work import work_of
from asf_project_runtime.workgraph.base import Emitted, Event, NewEvent, WorkGraph
from asf_project_runtime.workgraph.event_types import (
    ESCALATION_ANSWERED,
    ESCALATION_DEFERRED,
    ESCALATION_RAISED,
    HALT_REQUESTED,
    NAMED_EVENTS,
    REQUIREMENTS_DRAFTED,
    REQUIREMENTS_FINALIZED,
    RESUME_REQUESTED,
    TASK_ARCHITECT_APPROVED,
    TASK_ASSIGNED,
    TASK_DELETED,
    TASK_READY_FOR_REVIEW,
)

log = structlog.stdlib.get_logger(__name__)

USER = "user"
CATALOG_MISSING = "the catalog must define {events}"
CATALOG_MISMATCH = "the catalog's supervisor events must be {events}"
# A failed run's event, or a failed pass of the loop, is tried again after this long.
RETRY_DELAY = timedelta(minutes=1)
# Runs that fail for something their agent did are given up on after this many attempts; other
# failures, such as the model gateway or the sandbox service being down, retry until they pass.
MAX_ATTEMPTS = 3
SUPERVISOR_HANDLED = frozenset({HALT_REQUESTED, RESUME_REQUESTED, REQUIREMENTS_DRAFTED})


class Supervisor:
    """The work loop: picks the next event and has its handler run it.

    It only schedules; deciding what to do about an event is its handler's work.
    """

    def __init__(
        self,
        graph: WorkGraph,
        catalog: EventCatalog,
        team: Team,
        *,
        max_runs: int,
    ) -> None:
        if missing := NAMED_EVENTS - catalog.events.keys():
            raise ValueError(CATALOG_MISSING.format(events=sorted(missing)))
        supervised = {name for name, spec in catalog.events.items() if spec.handler == SUPERVISOR}
        if supervised != SUPERVISOR_HANDLED:
            raise ValueError(CATALOG_MISMATCH.format(events=sorted(SUPERVISOR_HANDLED)))
        self._graph = graph
        self._catalog = catalog
        self._team = team
        self._max_runs = max_runs
        self._runs: dict[int, tuple[Event, asyncio.Task[None]]] = {}
        self._wake = asyncio.Event()
        # Appends one at a time, so schedules count every event once.
        self._emitting = asyncio.Lock()
        self._halted = False
        # Each event's failed attempts' reasons, kept in memory: a restart gives a failing event
        # its attempts again.
        self._failures: dict[int, list[str]] = {}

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
        await self.emit([Emitted(HALT_REQUESTED)], USER)

    async def resume(self) -> None:
        await self.emit([Emitted(RESUME_REQUESTED)], USER)

    async def emit(
        self, emitted: Sequence[Emitted], emitted_by: str, *, handled: Event | None = None
    ) -> list[Event]:
        """Appends the events, with any schedule they complete.

        `handled` is marked done in the same append.
        """
        async with self._emitting:
            events = [await self._new_event(one, emitted_by) for one in emitted]
            events += [
                await self._new_event(one, SUPERVISOR) for one in await self._scheduled(emitted)
            ]
            appended = await self._graph.append(
                events, handled=None if handled is None else handled.id
            )
        self._wake.set()
        return appended

    async def _recover(self) -> None:
        # Runs are all or nothing: one the runtime didn't finish runs again from the start.
        for event in await self._graph.find(status="running"):
            await self._graph.requeue(event.id, None)
        handled = await self._graph.find(status="done", types=[HALT_REQUESTED, RESUME_REQUESTED])
        self._halted = bool(handled) and handled[-1].type == HALT_REQUESTED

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
        now = datetime.now(UTC)
        queued = await self._graph.find(status="queued")
        for event in sorted(queued, key=run_order):
            if event.handler == SUPERVISOR and is_due(event, now):
                await self._supervise(event)
        free = self._max_runs - len(self._runs)
        if not self._halted and free > 0:
            handlers = self._handlers(queued)
            startable = [e for e in queued if e.id in handlers]
            running = [event for event, _ in self._runs.values()]
            waiting = await self._awaiting_reply()
            for event in pick(startable, running=running, waiting=waiting, now=now, slots=free):
                await self._start(event, *handlers[event.id])
        upcoming = [e.not_before for e in queued if e.not_before is not None and e.not_before > now]
        return (min(upcoming) - now).total_seconds() if upcoming else None

    def _handlers(self, queued: Sequence[Event]) -> dict[int, tuple[str, Handler]]:
        handlers: dict[int, tuple[str, Handler]] = {}
        for event in queued:
            if event.handler is None or event.handler == SUPERVISOR:
                continue
            if (handler := self._team.handler(event.handler)) is not None:
                handlers[event.id] = (event.handler, handler)
        return handlers

    async def _supervise(self, event: Event) -> None:
        outcome: list[Emitted] = []
        if event.type == HALT_REQUESTED:
            self._halted = True
            for _, task in self._runs.values():
                task.cancel()
        elif event.type == RESUME_REQUESTED:
            self._halted = False
        elif event.type == REQUIREMENTS_DRAFTED:
            drafts_and_finals = [REQUIREMENTS_DRAFTED, REQUIREMENTS_FINALIZED]
            outcome = finalize_draft(event, await self._graph.find(types=drafts_and_finals))
        await self.emit(outcome, SUPERVISOR, handled=event)

    async def _start(self, event: Event, name: str, handler: Handler) -> None:
        await self._graph.start(event.id)
        self._runs[event.id] = (event, asyncio.create_task(self._run(event, name, handler)))

    async def _run(self, event: Event, name: str, handler: Handler) -> None:
        with structlog.contextvars.bound_contextvars(run_id=uuid4().hex, event_id=event.id):
            try:
                await self._attempt(event, name, handler)
            except asyncio.CancelledError:
                await self._graph.requeue(event.id, None)
                raise
            except ServiceError as exc:
                # A model error's cause can echo the prompt: our own errors are logged by type.
                log.warning(
                    "run_failed",
                    log_id="a4d93b",
                    handler=name,
                    event_type=event.type,
                    error_type=type(exc).__name__,
                )
                await self._graph.requeue(event.id, datetime.now(UTC) + RETRY_DELAY)
            except Exception:
                log.exception("run_failed", log_id="b81f3e", handler=name, event_type=event.type)
                await self._graph.requeue(event.id, datetime.now(UTC) + RETRY_DELAY)
            finally:
                del self._runs[event.id]
                self._wake.set()

    async def _rule_outcome(self, event: Event) -> list[Emitted] | None:
        """What the supervisor emits in place of the handler's run; None when the run goes on."""
        if concerns_deleted_task(event, await self._graph.find(types=[TASK_DELETED])):
            return []
        if event.type == TASK_READY_FOR_REVIEW:
            approvals = await self._graph.find(types=[TASK_ARCHITECT_APPROVED])
            return reuse_approval(event, approvals)
        return None

    async def _attempt(self, event: Event, name: str, handler: Handler) -> None:
        # A supervisor rule runs no agent, so its failure counts against none.
        if (rule_outcome := await self._rule_outcome(event)) is not None:
            await self.emit(rule_outcome, SUPERVISOR, handled=event)
            self._failures.pop(event.id, None)
            return
        try:
            failures = self._failures.get(event.id, [])
            outcome = await handler.handle(
                event,
                check_outcome=lambda emitted: self._check_outcome_and_routes(emitted, event, name),
                last_failure=failures[-1] if failures else None,
            )
            self._check_outcome(outcome, event, name)
            await self.emit(outcome, name, handled=event)
        except InvalidOutcomeError as exc:
            reason = exc.detail
        except AgentFaultError as exc:
            reason = exc.reason
        else:
            self._failures.pop(event.id, None)
            return
        await self._retry_or_give_up(event, name, reason)

    async def _retry_or_give_up(self, event: Event, name: str, reason: str) -> None:
        reasons = [*self._failures.pop(event.id, []), reason]
        log.warning(
            "agent_fault",
            log_id="e1b7c4",
            handler=name,
            event_type=event.type,
            attempts=len(reasons),
        )
        if len(reasons) < MAX_ATTEMPTS:
            self._failures[event.id] = reasons
            await self._graph.requeue(event.id, datetime.now(UTC) + RETRY_DELAY)
            return
        log.warning("run_given_up", log_id="3d9f20", handler=name, event_type=event.type)
        try:
            await self.emit(give_up(event, name, reasons), SUPERVISOR, handled=event)
        except InvalidOutcomeError:
            # The one waiting left the team, or nobody takes blocked tasks.
            await self.emit(record_given_up(event, name, reasons), SUPERVISOR, handled=event)

    async def _check_outcome_and_routes(
        self, outcome: Sequence[Emitted], answered: Event, name: str
    ) -> None:
        """Routes each event too: a route refused at the append comes after the work is kept."""
        self._check_outcome(outcome, answered, name)
        for emitted in outcome:
            await self._new_event(emitted, name)

    def _check_outcome(self, outcome: Sequence[Emitted], answered: Event, name: str) -> None:
        specs = [(emitted.type, self._catalog.events.get(emitted.type)) for emitted in outcome]
        handled = [(type_, spec) for type_, spec in specs if spec and spec.handler is not None]
        if len(handled) == 1:
            return
        work_type = work_of(answered).type
        ends = sum(bool(spec and work_type in spec.ends_flow_of) for _, spec in specs)
        if not handled and ends == 1:
            return
        others = [spec for type_, spec in handled if type_ != ESCALATION_DEFERRED]
        if (
            len(handled) == 2
            and len(others) == 1
            and others[0].with_deferral
            and isinstance(others[0].handler, NamedAgent)
            and self._team.resolve(others[0].handler.agent) == name
        ):
            return
        raise InvalidOutcomeError

    async def _awaiting_reply(self) -> set[str]:
        """The agents waiting for the answer to an escalation they raised.

        An escalation about a deleted task gets no answer, so nobody waits for it.
        """
        replies = await self._graph.find(types=[ESCALATION_ANSWERED, ESCALATION_DEFERRED])
        replied = [reply.payload.get("reply_to") for reply in replies]
        raised = await self._graph.find(types=[ESCALATION_RAISED])
        deletions = await self._graph.find(types=[TASK_DELETED])
        return {
            e.emitted_by
            for e in raised
            if e.id not in replied and not concerns_deleted_task(e, deletions)
        }

    async def _scheduled(self, emitted: Sequence[Emitted]) -> list[Emitted]:
        """The scheduled events these complete."""
        due: list[Emitted] = []
        for schedule in self._catalog.schedules:
            added = sum(one.type == schedule.of for one in emitted)
            if added:
                before = len(await self._graph.find(types=[schedule.of]))
                if (before + added) // schedule.every > before // schedule.every:
                    due.append(Emitted(schedule.append))
        return due

    async def _new_event(self, emitted: Emitted, emitted_by: str) -> NewEvent:
        spec = self._catalog.events.get(emitted.type)
        if spec is None:
            raise InvalidOutcomeError
        return NewEvent(
            type=emitted.type,
            emitted_by=emitted_by,
            handler=await self._route(emitted, spec.handler),
            priority=spec.priority,
            task=emitted.task,
            payload=emitted.payload,
            not_before=emitted.not_before,
        )

    async def _route(self, emitted: Emitted, route: Route | None) -> str | None:
        match route:
            case None:
                return None
            case "supervisor":
                return SUPERVISOR
            case NamedAgent(agent=agent):
                name = agent
            case AgentFromPayload(agent_field=field):
                name = emitted.payload.get(field)
            case "asker":
                asked = emitted.payload.get("reply_to")
                raised = await self._graph.find(types=[ESCALATION_RAISED])
                name = next((e.emitted_by for e in raised if e.id == asked), None)
            case "task_assignee":
                assignments = await self._graph.find(types=[TASK_ASSIGNED])
                latest = [e for e in assignments if e.task == emitted.task][-1:]
                name = latest[0].payload.get("assignee") if latest else None
        # Only the catalog's own supervisor route reaches the supervisor's rules; nothing goes to
        # the user, nor to an agent the project doesn't have.
        if not isinstance(name, str) or name in {SUPERVISOR, USER}:
            raise InvalidOutcomeError
        if (resolved := self._team.resolve(name)) is None:
            raise InvalidOutcomeError
        return resolved
