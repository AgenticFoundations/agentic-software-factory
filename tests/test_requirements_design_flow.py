import asyncio
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from asf_contracts.agents import PublishedAgent
from asf_contracts.project import DEFAULT_DRAFT_TIMEOUT_MINUTES
from asf_project_runtime.agents.agent_registry import AgentRegistry, ServedAgent
from asf_project_runtime.capabilities.catalog import project_capabilities
from asf_project_runtime.engine.engine import Engine, RunRequest
from asf_project_runtime.loop.catalog import event_catalog
from asf_project_runtime.loop.supervisor import Supervisor
from asf_project_runtime.loop.team import ProjectTeam
from asf_project_runtime.settings import requirements_draft_timeout
from asf_project_runtime.tools.run_work import RunWork
from asf_project_runtime.workgraph.base import Emitted, Event, NewEvent
from asf_project_runtime.workgraph.sqlite import SqliteWorkGraph
from conftest import DRAFT_TIMEOUT, FakeSandboxRunner, project_runtime_app, replying, tool_registry
from fastapi.testclient import TestClient
from pydantic import JsonValue
from pydantic_ai import ModelRetry
from pydantic_ai.messages import (
    ModelMessage,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo
from pydantic_ai_harness.conversation_store import SqliteConversationStore

DOCUMENT = {"document": "docs/design/booking.md", "commit": "c1"}
REQUIREMENTS = {
    "document": "docs/requirements/booking.sdoc",
    "commit": "r1",
    "changed_ids": ["B-FR-001"],
}


def member(
    number: int, name: str, role: str, tools: list[str], capabilities: Sequence[str] = ()
) -> dict[str, Any]:
    # The role doubles as the system prompt, so the scripted model knows whose run it is in.
    return {
        "id": f"00000000-0000-4000-8000-00000000000{number}",
        "agent_key": role,
        "name": name,
        "system_prompt": role,
        "tools": tools,
        "capabilities": list(capabilities),
        "skills": [],
        "permission_policy": "read_only",
    }


ARCHITECT_TOOLS = ["submit_design", "finalize_design", "answer_escalation", "raise_escalation"]
PM_TOOLS = [
    "record_requirements_draft",
    "finalize_requirements",
    "open_question",
    "list_open_questions",
    "resolve_question",
    "answer_escalation",
]
TEAM = [
    member(1, "architect-1", "architect", ARCHITECT_TOOLS),
    member(2, "challenger", "challenger", ["approve_design", "request_design_changes"]),
    member(3, "product-manager-1", "product-manager", PM_TOOLS, ["chat"]),
    member(4, "manager-1", "manager", []),
]

# Whose run it is (its role) and what the run was told, its prompt and the last tool error; the
# tool call it makes, if any.
Script = Callable[[str, str], ToolCallPart | None]


def told(messages: list[ModelMessage]) -> str:
    parts = [part for m in messages for part in m.parts]
    prompt = next(str(p.content) for p in parts if isinstance(p, UserPromptPart))
    retries = [str(p.content) for p in parts if isinstance(p, ToolReturnPart) and p.retry]
    return "\n\n".join([prompt, *retries[-1:]])


def design_loop(role: str, prompt: str) -> ToolCallPart | None:
    if role == "architect" and "pm.requirements.finalized" in prompt:
        return ToolCallPart("submit_design", DOCUMENT)
    if role == "architect" and "changes_requested" in prompt:
        return ToolCallPart("submit_design", {**DOCUMENT, "commit": "c2", "response": "Fixed."})
    if role == "architect" and "challenger.design.approved" in prompt:
        return ToolCallPart("finalize_design", {**DOCUMENT, "commit": "c2"})
    if role == "challenger" and '"commit": "c1"' in prompt:
        finding = {"severity": "high", "where": "Data", "problem": "No ids.", "fix": "Add ids."}
        return ToolCallPart("request_design_changes", {"findings": [finding]})
    if role == "challenger":
        return ToolCallPart("approve_design", {"suggestions": []})
    return None


def engine(tmp_path: Path, script: Script, offered: list[set[str]] | None = None) -> Engine:
    def reply(messages: list[ModelMessage], info: AgentInfo) -> str | ToolCallPart:
        if offered is not None:
            offered.append({tool.name for tool in info.function_tools})
        if any(isinstance(p, ToolReturnPart) and not p.retry for m in messages for p in m.parts):
            return "Done."
        call = script(info.instructions or "", told(messages))
        return "Nothing to do." if call is None else call

    return Engine(
        replying(reply),
        tool_registry(tmp_path / "events.sqlite"),
        project_capabilities(FakeSandboxRunner(tmp_path)),
        SqliteConversationStore(database=tmp_path / "conversations.sqlite"),
    )


@asynccontextmanager
async def project(
    tmp_path: Path, script: Script, offered: list[set[str]] | None = None
) -> AsyncIterator[Supervisor]:
    definitions = tmp_path / "agents.yaml"
    definitions.write_text(yaml.safe_dump(TEAM))
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    registry = AgentRegistry(definitions, engine(tmp_path, script, offered))
    supervisor = Supervisor(graph, event_catalog(), ProjectTeam(registry, graph), max_runs=1)
    async with supervisor.running():
        await supervisor.emit([Emitted("pm.requirements.finalized")], "product-manager-1")
        yield supervisor


def graph_of(tmp_path: Path) -> SqliteWorkGraph:
    return SqliteWorkGraph(tmp_path / "events.sqlite")


async def wait_for(graph: SqliteWorkGraph, event_type: str, count: int = 1) -> list[Event]:
    async with asyncio.timeout(5):
        while len(found := await graph.find(types=[event_type])) < count:
            await asyncio.sleep(0.01)
    return found


async def test_the_design_goes_through_review_until_it_is_finalized(tmp_path: Path) -> None:
    graph = graph_of(tmp_path)
    async with project(tmp_path, design_loop):
        (finalized,) = await wait_for(graph, "architect.design.finalized")
    flow = [(e.type, e.emitted_by) for e in await graph.find()]
    assert flow == [
        ("pm.requirements.finalized", "product-manager-1"),
        ("architect.design.drafted", "architect-1"),
        ("challenger.design.changes_requested", "challenger"),
        ("architect.design.drafted", "architect-1"),
        ("challenger.design.approved", "challenger"),
        ("architect.design.finalized", "architect-1"),
    ]
    assert finalized.payload == {**DOCUMENT, "commit": "c2"}


async def test_a_run_is_told_its_event_and_its_own_earlier_result(tmp_path: Path) -> None:
    prompts: list[str] = []

    def record(role: str, prompt: str) -> ToolCallPart | None:
        if role == "challenger":
            prompts.append(prompt)
        return design_loop(role, prompt)

    async with project(tmp_path, record):
        await wait_for(graph_of(tmp_path), "architect.design.finalized")
    first, second = prompts
    assert '"commit": "c1"' in first
    assert "Your earlier result" not in first
    assert "Your earlier result in this work: challenger.design.changes_requested" in second
    assert '"response": "Fixed."' in second


async def test_earlier_results_of_other_requirements_are_not_shown(tmp_path: Path) -> None:
    prompts: list[tuple[str, str]] = []

    def record(role: str, prompt: str) -> ToolCallPart | None:
        prompts.append((role, prompt))
        return design_loop(role, prompt)

    graph = graph_of(tmp_path)
    async with project(tmp_path, record) as supervisor:
        await wait_for(graph, "architect.design.finalized")
        del prompts[:]
        await supervisor.emit([Emitted("pm.requirements.finalized")], "product-manager-1")
        await wait_for(graph, "challenger.design.changes_requested", count=2)
    first_runs = dict(reversed(prompts))
    assert "Your earlier result" not in first_runs["architect"]
    assert "Your earlier result" not in first_runs["challenger"]


async def test_an_escalation_to_a_role_is_answered_by_the_agent_in_that_role(
    tmp_path: Path,
) -> None:
    offered: list[set[str]] = []

    def escalate(role: str, prompt: str) -> ToolCallPart | None:
        if role == "architect" and "pm.requirements.finalized" in prompt:
            return ToolCallPart("raise_escalation", {"to": "product-manager", "question": "Who?"})
        if role == "product-manager":
            return ToolCallPart("answer_escalation", {"answer": "All."})
        return None

    graph = graph_of(tmp_path)
    async with project(tmp_path, escalate, offered):
        (answer,) = await wait_for(graph, "any.escalation.answered")
    (raised,) = await graph.find(types=["any.escalation.raised"])
    assert (raised.handler, answer.handler) == ("product-manager-1", "architect-1")
    asked_on = {"type": "pm.requirements.finalized", "payload": {}}
    assert raised.payload["asked_on"] == asked_on
    assert answer.payload == {"reply_to": raised.id, "answer": "All.", "asked_on": asked_on}
    # Nobody reads the run, so it can't ask the user.
    assert all("ask_user_question" not in tools for tools in offered)


async def test_an_escalation_to_someone_the_project_lacks_is_refused_in_the_run(
    tmp_path: Path,
) -> None:
    def escalate(role: str, prompt: str) -> ToolCallPart | None:
        if role != "architect":
            return None
        to = "product-manager" if "No one in the team is `accountant`" in prompt else "accountant"
        return ToolCallPart("raise_escalation", {"to": to, "question": "Cost?"})

    graph = graph_of(tmp_path)
    async with project(tmp_path, escalate):
        (raised,) = await wait_for(graph, "any.escalation.raised")
    assert raised.handler == "product-manager-1"


async def test_a_challenger_sending_back_only_low_findings_is_told_to_approve(
    tmp_path: Path,
) -> None:
    low = {"severity": "low", "where": "Data", "problem": "Terse.", "fix": "Explain."}

    def review(role: str, prompt: str) -> ToolCallPart | None:
        if role == "architect" and "pm.requirements.finalized" in prompt:
            return ToolCallPart("submit_design", DOCUMENT)
        if role == "challenger" and "approve the design" in prompt:
            return ToolCallPart("approve_design", {"suggestions": [low]})
        if role == "challenger":
            return ToolCallPart("request_design_changes", {"findings": [low]})
        return None

    graph = graph_of(tmp_path)
    async with project(tmp_path, review):
        (approved,) = await wait_for(graph, "challenger.design.approved")
    assert approved.payload == {"suggestions": [low]}
    assert await graph.find(types=["challenger.design.changes_requested"]) == []


def test_a_run_hands_the_work_on_once() -> None:
    run_work = RunWork()
    run_work.hand_on(Emitted("architect.design.drafted"))
    with pytest.raises(ModelRetry):
        run_work.hand_on(Emitted("architect.design.drafted"))
    assert len(run_work.emitted) == 1


def pm(tmp_path: Path, script: Script) -> ServedAgent:
    definition = member(3, "product-manager-1", "product-manager", PM_TOOLS)
    return ServedAgent(PublishedAgent.model_validate(definition), engine(tmp_path, script))


def calling(call: ToolCallPart) -> Script:
    """A PM run that makes the call once, and stops when it is refused."""
    return lambda _role, told: call if told == "Go." else None


async def run(agent: ServedAgent, run_work: RunWork, run_id: str = "r1") -> None:
    request = RunRequest(
        conversation_id=run_id, run_id=run_id, parent_run_id=None, prompt="Go.", run_work=run_work
    )
    async for _ in await agent.start_run(request):
        pass


async def test_a_draft_waits_the_projects_timeout(tmp_path: Path) -> None:
    run_work = RunWork()
    before = datetime.now(UTC)
    await run(
        pm(tmp_path, calling(ToolCallPart("record_requirements_draft", REQUIREMENTS))), run_work
    )
    (draft,) = run_work.emitted
    assert (draft.type, draft.payload, run_work.saved) == (
        "pm.requirements.drafted",
        REQUIREMENTS,
        True,
    )
    assert draft.not_before is not None
    assert before + DRAFT_TIMEOUT <= draft.not_before <= datetime.now(UTC) + DRAFT_TIMEOUT


async def test_the_user_confirming_finalizes_the_requirements(tmp_path: Path) -> None:
    run_work = RunWork()
    await run(pm(tmp_path, calling(ToolCallPart("finalize_requirements", REQUIREMENTS))), run_work)
    assert [(e.type, e.payload, e.not_before) for e in run_work.emitted] == [
        ("pm.requirements.finalized", REQUIREMENTS, None)
    ]


def opened(question: str, provisional_answer: str | None) -> NewEvent:
    payload: dict[str, JsonValue] = {"question": question, "provisional_answer": provisional_answer}
    return NewEvent("pm.question.opened", "product-manager-1", payload=payload)


async def test_an_open_question_is_kept_until_it_is_resolved(tmp_path: Path) -> None:
    ask = {"question": "Guests?", "provisional_answer": "Not for now."}
    asked = RunWork()
    await run(pm(tmp_path, calling(ToolCallPart("open_question", ask))), asked)
    assert [(e.type, e.payload) for e in asked.emitted] == [("pm.question.opened", ask)]
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    (question,) = await graph.append([opened("Guests?", "Not for now.")])
    answer = {"question_id": question.id, "answer": "Yes, one."}
    resolved = RunWork()
    await run(pm(tmp_path, calling(ToolCallPart("resolve_question", answer))), resolved, "r2")
    assert [(e.type, e.payload) for e in resolved.emitted] == [("pm.question.resolved", answer)]


def on(event_type: str, payload: Mapping[str, JsonValue] | None = None) -> RunWork:
    """The work of a run on an event of this type, as the work loop starts it."""
    event = Event(
        id=7,
        type=event_type,
        status="running",
        emitted_by="architect-1",
        handler="product-manager-1",
        priority=2,
        task=None,
        payload=payload or {},
        not_before=None,
        created_at=datetime.now(UTC),
    )
    return RunWork(event=event, resolve=lambda name: name)


@pytest.mark.parametrize("tool", ["record_requirements_draft", "finalize_requirements"])
async def test_requirements_change_only_in_the_chat(tmp_path: Path, tool: str) -> None:
    run_work = on("any.escalation.raised")
    await run(pm(tmp_path, calling(ToolCallPart(tool, REQUIREMENTS))), run_work)
    assert run_work.emitted == []


@pytest.mark.parametrize(
    "other",
    [
        pytest.param(
            ToolCallPart("raise_escalation", {"to": "qa", "question": "Which browsers?"}),
            id="passed-on",
        ),
        pytest.param(ToolCallPart("submit_design", DOCUMENT), id="design-changed-instead"),
    ],
)
async def test_a_run_on_an_escalation_ends_by_answering_it(
    tmp_path: Path, other: ToolCallPart
) -> None:
    def answer(_role: str, told: str) -> ToolCallPart:
        if "answer_escalation" in told:
            return ToolCallPart("answer_escalation", {"answer": "Ask QA about the rest."})
        return other

    architect = ServedAgent(PublishedAgent.model_validate(TEAM[0]), engine(tmp_path, answer))
    asked_on = {"type": "architect.design.drafted", "payload": DOCUMENT}
    run_work = on("any.escalation.raised", {"to": "architect", "asked_on": asked_on})
    await run(architect, run_work)
    reply = {"reply_to": 7, "answer": "Ask QA about the rest.", "asked_on": asked_on}
    assert [(e.type, e.payload) for e in run_work.emitted] == [("any.escalation.answered", reply)]


async def test_asking_again_on_an_answer_keeps_the_work_it_was_asked_on(tmp_path: Path) -> None:
    question = {"to": "product-manager", "question": "And refunds?"}
    architect = ServedAgent(
        PublishedAgent.model_validate(TEAM[0]),
        engine(tmp_path, lambda _role, _told: ToolCallPart("raise_escalation", question)),
    )
    asked_on = {"type": "pm.requirements.finalized", "payload": REQUIREMENTS}
    run_work = on(
        "any.escalation.answered", {"reply_to": 3, "answer": "Members.", "asked_on": asked_on}
    )
    await run(architect, run_work)
    (raised,) = run_work.emitted
    assert raised.payload == {**question, "asked_on": asked_on}


async def test_only_a_run_on_an_escalation_answers_one(tmp_path: Path) -> None:
    run_work = RunWork()
    await run(
        pm(tmp_path, calling(ToolCallPart("answer_escalation", {"answer": "Yes."}))), run_work
    )
    assert run_work.emitted == []


async def test_only_an_open_question_can_be_resolved(tmp_path: Path) -> None:
    answer = {"question_id": 7, "answer": "Yes."}
    run_work = RunWork()
    await run(pm(tmp_path, calling(ToolCallPart("resolve_question", answer))), run_work)
    assert run_work.emitted == []


def test_the_open_questions_are_listed_oldest_first(tmp_path: Path) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    first, second, third = asyncio.run(
        graph.append([opened("Guests?", None), opened("Refunds?", "No."), opened("Hours?", None)])
    )
    payload: dict[str, JsonValue] = {"question_id": first.id, "answer": "Yes."}
    asyncio.run(
        graph.append([NewEvent("pm.question.resolved", "product-manager-1", payload=payload)])
    )
    with TestClient(project_runtime_app()) as client:
        items = client.get("/public/questions").json()["items"]
    assert [(q["id"], q["question"], q["provisional_answer"]) for q in items] == [
        (second.id, "Refunds?", "No."),
        (third.id, "Hours?", None),
    ]


def test_the_draft_timeout_is_the_projects_or_the_default(tmp_path: Path) -> None:
    settings = tmp_path / "project.yaml"
    settings.write_text(yaml.safe_dump({"requirements_draft_timeout_minutes": 15}))
    assert requirements_draft_timeout(settings).total_seconds() == 15 * 60
    assert requirements_draft_timeout(None).total_seconds() == DEFAULT_DRAFT_TIMEOUT_MINUTES * 60
