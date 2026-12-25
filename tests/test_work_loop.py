import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from asf_project_runtime.loop import supervisor as supervisor_module
from asf_project_runtime.loop.catalog import EventCatalog, EventSpec, Schedule, event_catalog
from asf_project_runtime.loop.errors import InvalidOutcomeError
from asf_project_runtime.loop.handler import AgentFaultError, Handler
from asf_project_runtime.loop.pick import pick
from asf_project_runtime.loop.rules import GAVE_UP, NO_ANSWER, TASK_GIVEN_UP
from asf_project_runtime.loop.supervisor import Supervisor
from asf_project_runtime.workgraph.base import Emitted, Event, NewEvent
from asf_project_runtime.workgraph.sqlite import Base, SqliteWorkGraph
from conftest import Start, project_runtime_app
from pydantic import JsonValue, ValidationError
from sqlalchemy import create_engine

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)

Reply = Callable[[Event], Sequence[Emitted]]


def by_type(replies: Mapping[str, Sequence[Emitted]]) -> Reply:
    return lambda event: replies[event.type]


# For an agent the test expects never to run.
NO_REPLIES = by_type({})


@dataclass
class FakeAgent:
    """Answers each event with what `reply` makes of it; with a gate, once the gate opens."""

    reply: Reply = NO_REPLIES
    gate: asyncio.Event | None = None
    seen: list[Event] = field(default_factory=list[Event])
    last_failures: list[str | None] = field(default_factory=list[str | None])

    async def handle(
        self,
        event: Event,
        *,
        check_outcome: Callable[[Sequence[Emitted]], Awaitable[None]],
        last_failure: str | None,
    ) -> Sequence[Emitted]:
        self.seen.append(event)
        self.last_failures.append(last_failure)
        if self.gate is not None:
            await self.gate.wait()
        outcome = self.reply(event)
        await check_outcome(outcome)
        return outcome


async def until(condition: Callable[[], Awaitable[bool]]) -> None:
    async with asyncio.timeout(5):
        while not await condition():
            await asyncio.sleep(0.01)


@pytest.fixture
def graph(tmp_path: Path) -> SqliteWorkGraph:
    return SqliteWorkGraph(tmp_path / "events.sqlite")


@dataclass
class Loop:
    graph: SqliteWorkGraph
    supervisor: Supervisor

    async def emit(self, *emitted: Emitted, emitted_by: str = "product-manager") -> list[Event]:
        return await self.supervisor.emit(emitted, emitted_by)

    async def get(self, event_id: int) -> Event:
        return next(e for e in await self.graph.find() if e.id == event_id)

    async def of_type(self, event_type: str) -> list[Event]:
        return await self.graph.find(types=[event_type])

    async def wait_done(self, event_id: int) -> None:
        async def done() -> bool:
            return (await self.get(event_id)).status == "done"

        await until(done)

    async def wait_for(self, event_type: str, count: int = 1) -> list[Event]:
        async def emitted() -> bool:
            return len(await self.of_type(event_type)) >= count

        await until(emitted)
        return await self.of_type(event_type)


# The project's agents, by name; a test runs only some of them.
TEAM = frozenset(
    {"product-manager", "architect", "challenger", "manager", "qa", "developer-1", "developer-2"}
)


@dataclass(frozen=True)
class FakeTeam:
    agents: Mapping[str, Handler]
    names: frozenset[str] = TEAM

    def resolve(self, name_or_role: str) -> str | None:
        return name_or_role if name_or_role in self.names | self.agents.keys() else None

    def handler(self, name: str) -> Handler | None:
        return self.agents.get(name)


@asynccontextmanager
async def work_loop(
    graph: SqliteWorkGraph,
    agents: Mapping[str, FakeAgent],
    max_runs: int = 1,
    catalog: EventCatalog | None = None,
) -> AsyncIterator[Loop]:
    catalog = catalog or event_catalog()
    supervisor = Supervisor(graph, catalog, FakeTeam(agents), max_runs=max_runs)
    async with supervisor.running():
        yield Loop(graph, supervisor)


def assigned(task: str) -> Emitted:
    return Emitted("manager.task.assigned", task=task, payload={"assignee": "developer-1"})


def queued(
    event_id: int,
    handler: str,
    *,
    priority: int = 2,
    event_type: str = "pm.requirements.finalized",
    task: str | None = None,
) -> Event:
    return Event(
        id=event_id,
        type=event_type,
        status="queued",
        emitted_by="product-manager",
        handler=handler,
        priority=priority,
        task=task,
        payload={},
        not_before=None,
        created_at=NOW,
    )


@pytest.mark.parametrize(
    ("candidates", "running", "waiting", "slots", "expected"),
    [
        pytest.param(
            [queued(1, "a", priority=4), queued(2, "b"), queued(3, "c")],
            [],
            set[str](),
            3,
            [2, 3, 1],
            id="highest-priority-then-oldest",
        ),
        pytest.param(
            [replace(queued(1, "a"), not_before=NOW + timedelta(seconds=1)), queued(2, "b")],
            [],
            set[str](),
            2,
            [2],
            id="not-before-its-time",
        ),
        pytest.param([queued(1, "a")], [queued(9, "a")], set[str](), 1, [], id="handler-running"),
        pytest.param(
            [queued(1, "a", task="t1"), queued(2, "b", task="t2")],
            [queued(9, "c", task="t1")],
            set[str](),
            2,
            [2],
            id="task-has-a-run",
        ),
        pytest.param(
            [
                queued(1, "a", event_type="manager.task.assigned", priority=4),
                queued(2, "a", event_type="any.escalation.raised"),
            ],
            [],
            {"a"},
            2,
            [2],
            id="waiting-agent-takes-only-escalations-raised-to-it",
        ),
        pytest.param(
            [queued(1, "a"), queued(2, "a"), queued(3, "b", task="t"), queued(4, "c", task="t")],
            [],
            set[str](),
            4,
            [1, 3],
            id="slots-never-share-a-handler-or-task",
        ),
        pytest.param(
            [queued(1, "a"), queued(2, "b"), queued(3, "c")],
            [],
            set[str](),
            2,
            [1, 2],
            id="no-more-than-the-free-slots",
        ),
    ],
)
def test_the_pick_rule(
    candidates: list[Event],
    running: list[Event],
    waiting: set[str],
    slots: int,
    expected: list[int],
) -> None:
    picked = pick(candidates, running=running, waiting=waiting, now=NOW, slots=slots)
    assert [e.id for e in picked] == expected


async def test_each_event_goes_to_its_handler_with_what_its_emitter_wrote(
    graph: SqliteWorkGraph,
) -> None:
    architect = FakeAgent(
        by_type(
            {
                "pm.requirements.finalized": [
                    Emitted("architect.design.drafted", payload={"v": 1})
                ],
                "challenger.design.approved": [Emitted("architect.design.finalized")],
            }
        )
    )
    challenger = FakeAgent(
        by_type({"architect.design.drafted": [Emitted("challenger.design.approved")]})
    )
    async with work_loop(graph, {"architect": architect, "challenger": challenger}) as loop:
        await loop.emit(Emitted("pm.requirements.finalized"))
        (finalized,) = await loop.wait_for("architect.design.finalized")
    assert [e.type for e in architect.seen] == [
        "pm.requirements.finalized",
        "challenger.design.approved",
    ]
    assert [(e.emitted_by, e.payload) for e in challenger.seen] == [("architect", {"v": 1})]
    assert (finalized.emitted_by, finalized.handler, finalized.status) == (
        "architect",
        "manager",
        "queued",
    )


@pytest.mark.parametrize(
    ("outcome", "valid"),
    [
        pytest.param(
            [Emitted("manager.task.created"), Emitted("architect.design.drafted")],
            True,
            id="records-beside-one-handled-event",
        ),
        pytest.param(
            [
                Emitted("any.escalation.deferred", payload={"reply_to": 1}),
                Emitted("architect.design.reopened"),
            ],
            True,
            id="deferral-with-reopened-work",
        ),
        pytest.param(
            [
                Emitted("any.escalation.deferred", payload={"reply_to": 1}),
                Emitted("architect.design.drafted"),
            ],
            False,
            id="deferral-with-other-work",
        ),
        pytest.param(
            [Emitted("architect.review.no_change")], False, id="record-that-ends-another-flow"
        ),
        pytest.param([Emitted("manager.task.created")], False, id="only-records-that-go-on"),
        pytest.param(
            [Emitted("architect.design.drafted"), Emitted("architect.design.drafted")],
            False,
            id="two-handled-events",
        ),
        pytest.param([Emitted("architect.design.dreamed")], False, id="unknown-event"),
        pytest.param(
            [
                Emitted("any.escalation.deferred", payload={"reply_to": 1}),
                Emitted("manager.plan.reopened"),
            ],
            False,
            id="deferral-with-another-agents-reopened-work",
        ),
        pytest.param([Emitted("any.escalation.raised")], False, id="escalation-to-nobody"),
        pytest.param(
            [Emitted("any.escalation.raised", payload={"to": "supervisor"})],
            False,
            id="escalation-to-the-supervisor",
        ),
        pytest.param(
            [Emitted("any.escalation.answered", payload={"reply_to": 99})],
            False,
            id="answer-to-no-escalation",
        ),
        pytest.param(
            [Emitted("qa.task.approved", task="t9")], False, id="review-of-an-unassigned-task"
        ),
    ],
)
async def test_a_run_ends_with_one_handled_event_or_runs_again_later(
    graph: SqliteWorkGraph, outcome: list[Emitted], valid: bool
) -> None:
    architect = FakeAgent(
        lambda event: outcome if event.type == "pm.requirements.finalized" else []
    )
    async with work_loop(graph, {"architect": architect}) as loop:
        # The escalation a deferral replies to: event 1, raised by the challenger.
        await loop.emit(
            Emitted("any.escalation.raised", payload={"to": "qa"}), emitted_by="challenger"
        )
        (finalized,) = await loop.emit(Emitted("pm.requirements.finalized"))
        if valid:
            await loop.wait_done(finalized.id)
        else:
            await until(lambda: _retried(loop, finalized.id))
    emitted = [e.type for e in await graph.find()][2:]
    assert emitted == ([e.type for e in outcome] if valid else [])


@pytest.mark.parametrize(
    ("outcome", "valid"),
    [
        pytest.param([Emitted("architect.review.no_change")], True, id="alone"),
        pytest.param(
            [Emitted("architect.review.no_change"), Emitted("manager.task.created")],
            True,
            id="beside-other-records",
        ),
        pytest.param(
            [Emitted("architect.review.no_change"), Emitted("architect.review.no_change")],
            False,
            id="twice",
        ),
    ],
)
async def test_a_review_that_changes_nothing_ends_its_flow(
    graph: SqliteWorkGraph, outcome: list[Emitted], valid: bool
) -> None:
    architect = FakeAgent(lambda _event: outcome)
    async with work_loop(graph, {"architect": architect}) as loop:
        (review,) = await loop.emit(
            Emitted("schedule.architecture.review_due"), emitted_by="supervisor"
        )
        if valid:
            await loop.wait_done(review.id)
        else:
            await until(lambda: _retried(loop, review.id))
    emitted = [e.type for e in await graph.find()][1:]
    assert emitted == ([e.type for e in outcome] if valid else [])


async def _retried(loop: Loop, event_id: int) -> bool:
    event = await loop.get(event_id)
    return event.status == "queued" and event.not_before is not None


async def test_replies_go_to_the_asker_and_task_reviews_to_the_task_developer(
    graph: SqliteWorkGraph,
) -> None:
    architect = FakeAgent(
        lambda asked: [Emitted("any.escalation.answered", payload={"reply_to": asked.id})]
    )
    qa = FakeAgent(by_type({"any.escalation.answered": [Emitted("qa.task.approved", task="t1")]}))
    async with work_loop(graph, {"architect": architect, "qa": qa}) as loop:
        await loop.emit(assigned("t1"), emitted_by="manager")
        await loop.emit(
            Emitted("any.escalation.raised", payload={"to": "architect"}), emitted_by="qa"
        )
        (approved,) = await loop.wait_for("qa.task.approved")
    assert [e.type for e in architect.seen] == ["any.escalation.raised"]
    assert [e.type for e in qa.seen] == ["any.escalation.answered"]
    assert approved.handler == "developer-1"


async def test_an_agent_waiting_on_its_escalation_takes_only_the_reply(
    graph: SqliteWorkGraph,
) -> None:
    developer = FakeAgent(lambda _event: [Emitted("developer.task.ready_for_review", task="t2")])
    async with work_loop(graph, {"developer-1": developer}) as loop:
        (raised,) = await loop.emit(
            Emitted("any.escalation.raised", payload={"to": "qa"}), emitted_by="developer-1"
        )
        (task,) = await loop.emit(assigned("t2"), emitted_by="manager")
        await asyncio.sleep(0.2)
        assert developer.seen == []
        await loop.emit(
            Emitted("any.escalation.deferred", payload={"reply_to": raised.id}),
            emitted_by="qa",
        )
        await loop.wait_done(task.id)
    assert [e.type for e in developer.seen] == ["any.escalation.deferred", "manager.task.assigned"]


def failing() -> Reply:
    """Fails each attempt for its agent, with the attempt's number in the reason."""
    attempts: list[Event] = []

    def reply(event: Event) -> Sequence[Emitted]:
        attempts.append(event)
        reason = f"broke {len(attempts)}"
        raise AgentFaultError(reason)

    return reply


def gave_up(agent: str, event_type: str) -> str:
    return GAVE_UP.format(agent=agent, attempts=3, event_type=event_type, reason="broke 3")


@pytest.fixture
def quick_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(supervisor_module, "RETRY_DELAY", timedelta(0))


@pytest.mark.usefixtures("quick_retries")
@pytest.mark.parametrize(
    ("emitted", "emitted_by", "agent", "ending"),
    [
        pytest.param(
            Emitted("any.escalation.raised", payload={"to": "qa"}),
            "product-manager",
            "qa",
            ("any.escalation.answered", "product-manager", "answer", NO_ANSWER.format(agent="qa")),
            id="an-escalation-is-answered-for-its-asker",
        ),
        pytest.param(
            Emitted("any.escalation.raised", payload={"to": "qa"}),
            "an-agent-since-removed",
            "qa",
            ("supervisor.run.given_up", None, "reason", gave_up("qa", "any.escalation.raised")),
            id="an-escalation-whose-asker-left-is-recorded",
        ),
        pytest.param(
            assigned("t1"),
            "manager",
            "developer-1",
            (
                "developer.task.blocked",
                "manager",
                "reason",
                gave_up("developer-1", "manager.task.assigned") + TASK_GIVEN_UP,
            ),
            id="a-task-blocks-for-the-manager",
        ),
        pytest.param(
            Emitted("pm.requirements.finalized"),
            "product-manager",
            "architect",
            (
                "supervisor.run.given_up",
                None,
                "reason",
                gave_up("architect", "pm.requirements.finalized"),
            ),
            id="anything-else-is-recorded",
        ),
    ],
)
async def test_a_run_that_keeps_failing_is_given_up_on_and_its_waiter_told(
    graph: SqliteWorkGraph,
    emitted: Emitted,
    emitted_by: str,
    agent: str,
    ending: tuple[str, str | None, str, str],
) -> None:
    ending_type, handler, field_name, text = ending
    fails = FakeAgent(failing())
    async with work_loop(graph, {agent: fails}) as loop:
        (event,) = await loop.emit(emitted, emitted_by=emitted_by)
        (ended,) = await loop.wait_for(ending_type)
        await loop.wait_done(event.id)
    assert fails.last_failures == [None, "broke 1", "broke 2"]
    assert (ended.task, ended.handler, ended.payload[field_name]) == (event.task, handler, text)


@pytest.mark.usefixtures("quick_retries")
async def test_a_refused_outcome_counts_against_its_agent_and_its_next_attempt_is_told_why(
    graph: SqliteWorkGraph,
) -> None:
    architect = FakeAgent(lambda _event: [])
    async with work_loop(graph, {"architect": architect}) as loop:
        (finalized,) = await loop.emit(Emitted("pm.requirements.finalized"))
        await loop.wait_for("supervisor.run.given_up")
        await loop.wait_done(finalized.id)
    assert architect.last_failures == [None, InvalidOutcomeError.detail, InvalidOutcomeError.detail]


@pytest.mark.usefixtures("quick_retries")
async def test_a_run_failing_for_its_infrastructure_runs_again_until_it_passes(
    graph: SqliteWorkGraph,
) -> None:
    calls: list[Event] = []

    def flaky(event: Event) -> Sequence[Emitted]:
        calls.append(event)
        if len(calls) <= supervisor_module.MAX_ATTEMPTS:
            raise ConnectionError
        return [Emitted("architect.design.drafted")]

    architect = FakeAgent(flaky)
    async with work_loop(graph, {"architect": architect}) as loop:
        (finalized,) = await loop.emit(Emitted("pm.requirements.finalized"))
        await loop.wait_done(finalized.id)
    assert architect.last_failures == [None] * (supervisor_module.MAX_ATTEMPTS + 1)
    assert [e.type for e in await graph.find()] == [
        "pm.requirements.finalized",
        "architect.design.drafted",
    ]


async def test_a_halt_cancels_the_run_and_resume_runs_it_from_the_start(
    graph: SqliteWorkGraph,
) -> None:
    gate = asyncio.Event()
    architect = FakeAgent(lambda _event: [Emitted("architect.design.drafted")], gate=gate)
    async with work_loop(graph, {"architect": architect}) as loop:
        (finalized,) = await loop.emit(Emitted("pm.requirements.finalized"))
        await until(lambda: _seen(architect, 1))
        await loop.supervisor.halt()
        await until(lambda: _queued(loop, finalized.id))
        await asyncio.sleep(0.2)
        assert len(architect.seen) == 1
        gate.set()
        await loop.supervisor.resume()
        await loop.wait_done(finalized.id)
    assert len(architect.seen) == 2


async def _seen(agent: FakeAgent, count: int) -> bool:
    return len(agent.seen) >= count


async def _queued(loop: Loop, event_id: int) -> bool:
    return (await loop.get(event_id)).status == "queued"


async def test_after_a_restart_unfinished_runs_go_again_and_a_halt_holds(tmp_path: Path) -> None:
    path = tmp_path / "events.sqlite"
    before = SqliteWorkGraph(path)
    (left,) = await before.append(
        [NewEvent("pm.requirements.finalized", "product-manager", "architect", 2)]
    )
    await before.start(left.id)
    architect = FakeAgent(lambda _event: [Emitted("architect.design.drafted")])
    async with work_loop(SqliteWorkGraph(path), {"architect": architect}) as loop:
        await loop.wait_done(left.id)
        await loop.supervisor.halt()
        (halt,) = await loop.of_type("user.project.halt_requested")
        await loop.wait_done(halt.id)
    async with work_loop(SqliteWorkGraph(path), {"architect": architect}) as loop:
        (held,) = await loop.emit(Emitted("pm.requirements.finalized"))
        await asyncio.sleep(0.2)
        assert (await loop.get(held.id)).status == "queued"
    assert len(architect.seen) == 1


async def test_a_draft_nobody_confirms_is_finalized_as_written_once_its_timeout_passes(
    graph: SqliteWorkGraph,
) -> None:
    due = datetime.now(UTC) + timedelta(seconds=0.2)
    async with work_loop(graph, {}) as loop:
        (draft,) = await loop.emit(
            Emitted("pm.requirements.drafted", payload={"version": 3}, not_before=due)
        )
        (finalized,) = await loop.wait_for("pm.requirements.finalized")
        assert (await loop.get(draft.id)).status == "done"
    assert finalized.payload == {"version": 3, "reason": "timeout"}
    assert finalized.emitted_by == "supervisor"
    assert finalized.created_at >= due


@pytest.mark.parametrize(
    "later",
    [
        pytest.param(
            Emitted("pm.requirements.drafted", not_before=datetime.now(UTC) + timedelta(hours=1)),
            id="newer-draft",
        ),
        pytest.param(Emitted("pm.requirements.finalized"), id="confirmed-by-the-user"),
    ],
)
async def test_a_later_draft_or_finalize_leaves_a_draft_without_effect(
    graph: SqliteWorkGraph, later: Emitted
) -> None:
    soon = datetime.now(UTC) + timedelta(seconds=0.1)
    async with work_loop(graph, {}) as loop:
        draft, _ = await loop.emit(Emitted("pm.requirements.drafted", not_before=soon), later)
        await loop.wait_done(draft.id)
    finalized = await graph.find(types=["pm.requirements.finalized"])
    assert all(e.emitted_by == "product-manager" for e in finalized)


@pytest.mark.parametrize(
    ("commit", "architect_reviews"),
    [
        pytest.param("c1", False, id="approved-commit-goes-straight-to-qa"),
        pytest.param("c2", True, id="new-commit-goes-to-the-architect"),
    ],
)
async def test_the_architect_reviews_each_commit_once(
    graph: SqliteWorkGraph, commit: str, architect_reviews: bool
) -> None:
    architect = FakeAgent(lambda _event: [Emitted("architect.task.changes_requested", task="t1")])
    qa = FakeAgent(lambda _event: [Emitted("qa.task.changes_requested", task="t1")])
    async with work_loop(graph, {"architect": architect, "qa": qa}) as loop:
        approval = Emitted("architect.task.approved", task="t1", payload={"commit": "c1"})
        await loop.emit(assigned("t1"), approval, emitted_by="manager")
        await until(lambda: _seen(qa, 1))
        (ready,) = await loop.emit(
            Emitted("developer.task.ready_for_review", task="t1", payload={"commit": commit}),
            emitted_by="developer-1",
        )
        await loop.wait_done(ready.id)
        approvals = await loop.of_type("architect.task.approved")
    assert bool(architect.seen) == architect_reviews
    handed_in = {"commit": "c1", "handed_in": {"commit": "c1"}}
    reused = [] if architect_reviews else [("supervisor", handed_in)]
    assert [(e.emitted_by, e.payload) for e in approvals[1:]] == reused


async def test_a_run_on_an_answer_ends_as_for_the_work_it_was_asked_on(
    graph: SqliteWorkGraph,
) -> None:
    manager = FakeAgent(lambda _event: [Emitted("manager.plan.completed")])
    async with work_loop(graph, {"manager": manager}) as loop:
        (raised,) = await graph.append(
            [NewEvent("any.escalation.raised", "manager", payload={"to": "architect"})]
        )
        asked_on: dict[str, JsonValue] = {
            "type": "developer.task.completed",
            "payload": {},
            "id": raised.id - 1,
        }
        payload: dict[str, JsonValue] = {"reply_to": raised.id, "asked_on": asked_on}
        (answer,) = await loop.emit(
            Emitted("any.escalation.answered", payload=payload), emitted_by="architect"
        )
        await loop.wait_done(answer.id)
    assert [e.type for e in await graph.find()][-1] == "manager.plan.completed"


async def test_work_on_a_deleted_task_ends_without_effect(graph: SqliteWorkGraph) -> None:
    developer = FakeAgent()
    async with work_loop(graph, {"developer-1": developer}) as loop:
        await loop.emit(Emitted("manager.task.deleted", task="t1"), emitted_by="manager")
        (task,) = await loop.emit(assigned("t1"), emitted_by="manager")
        await loop.wait_done(task.id)
    assert developer.seen == []
    assert len(await graph.find()) == 2


async def test_a_schedule_appends_its_event_every_so_many_of_another(
    graph: SqliteWorkGraph,
) -> None:
    review = Schedule(
        every=5, of="developer.task.completed", append="schedule.architecture.review_due"
    )
    catalog = event_catalog().model_copy(update={"schedules": (review,)})
    async with work_loop(graph, {}, catalog=catalog) as loop:
        for task in range(1, 11):
            appended = await loop.emit(
                Emitted("developer.task.completed", task=str(task)), emitted_by="developer-1"
            )
            expected = ["schedule.architecture.review_due"] if task % 5 == 0 else []
            assert [e.type for e in appended[1:]] == expected
        reviews = await loop.of_type("schedule.architecture.review_due")
    assert {(e.emitted_by, e.handler) for e in reviews} == {("supervisor", "architect")}


@pytest.mark.parametrize("slots", [1, 2])
async def test_no_more_runs_go_at_once_than_the_slots(graph: SqliteWorkGraph, slots: int) -> None:
    gate = asyncio.Event()
    architect = FakeAgent(lambda _event: [Emitted("architect.design.drafted")], gate=gate)
    manager = FakeAgent(lambda _event: [Emitted("manager.plan.reopened")], gate=gate)
    agents = {"architect": architect, "manager": manager}
    async with work_loop(graph, agents, max_runs=slots) as loop:
        await loop.emit(Emitted("pm.requirements.finalized"))
        await loop.emit(Emitted("architect.design.finalized"), emitted_by="architect")
        await until(lambda: _started(slots, *agents.values()))
        await asyncio.sleep(0.2)
        assert sum(bool(agent.seen) for agent in agents.values()) == slots
        gate.set()


async def _started(count: int, *agents: FakeAgent) -> bool:
    return sum(bool(agent.seen) for agent in agents) >= count


@pytest.mark.parametrize(
    ("change", "refusal"),
    [
        pytest.param(
            lambda events: events | {"pm.requirements.drafted": events["architect.design.drafted"]},
            "supervisor events",
            id="moves-a-supervisor-rule",
        ),
        pytest.param(
            lambda events: {k: v for k, v in events.items() if k != "manager.task.deleted"},
            "must define",
            id="leaves-out-an-event-the-supervisor-names",
        ),
    ],
)
def test_the_supervisor_refuses_a_catalog_its_rules_cannot_work_with(
    graph: SqliteWorkGraph,
    change: Callable[[dict[str, EventSpec]], dict[str, EventSpec]],
    refusal: str,
) -> None:
    shipped = event_catalog()
    catalog = EventCatalog(events=change(shipped.events), schedules=shipped.schedules)
    with pytest.raises(ValueError, match=refusal):
        Supervisor(graph, catalog, FakeTeam({}), max_runs=1)


@pytest.mark.parametrize(
    "catalog",
    [
        pytest.param({"events": {"a.b.c": {"priority": 1}}}, id="priority-without-handler"),
        pytest.param({"events": {"a.b.c": {"handler": "asker"}}}, id="handler-without-priority"),
        pytest.param(
            {"events": {"a.b.c": {"priority": 1, "handler": "asker", "with_deferral": True}}},
            id="deferral-to-an-agent-found-at-run-time",
        ),
        pytest.param(
            {
                "events": {
                    "a.b.c": {"priority": 1, "handler": "asker"},
                    "a.b.d": {"priority": 1, "handler": "asker", "ends_flow_of": ["a.b.c"]},
                }
            },
            id="flow-end-with-a-handler",
        ),
        pytest.param({"events": {"a.b.d": {"ends_flow_of": ["x"]}}}, id="end-of-unknown-flow"),
        pytest.param(
            {"events": {"a.b.c": {}}, "schedules": [{"every": 2, "of": "a.b.c", "append": "x"}]},
            id="schedule-of-unknown-event",
        ),
    ],
)
def test_a_catalog_that_cannot_route_its_events_is_refused(catalog: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        EventCatalog.model_validate(catalog)


async def test_a_requeue_leaves_an_event_whose_outcome_landed(graph: SqliteWorkGraph) -> None:
    (event,) = await graph.append([NewEvent("pm.requirements.finalized", "pm", "architect", 2)])
    await graph.start(event.id)
    await graph.append([NewEvent("architect.design.drafted", "architect")], handled=event.id)
    await graph.requeue(event.id, None)
    assert next(e for e in await graph.find() if e.id == event.id).status == "done"


def test_the_migrations_create_the_tables_the_code_uses(tmp_path: Path) -> None:
    path = tmp_path / "events.sqlite"
    SqliteWorkGraph(path)
    with create_engine(f"sqlite:///{path}").connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []


def test_the_control_plane_halts_and_resumes_the_work(start: Start, tmp_path: Path) -> None:
    client = start(project_runtime_app())
    assert client.post("/halt").status_code == 204
    assert client.post("/resume").status_code == 204
    events = asyncio.run(SqliteWorkGraph(tmp_path / "events.sqlite").find())
    assert [e.type for e in events] == [
        "user.project.halt_requested",
        "user.project.resume_requested",
    ]
