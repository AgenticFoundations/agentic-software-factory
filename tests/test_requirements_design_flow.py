import asyncio
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from asf_contracts.agents import PublishedAgent
from asf_project_runtime.agents.agent_registry import AgentRegistry, ServedAgent
from asf_project_runtime.capabilities.catalog import project_capabilities
from asf_project_runtime.engine.engine import Engine, RunRequest
from asf_project_runtime.loop.catalog import event_catalog
from asf_project_runtime.loop.supervisor import Supervisor
from asf_project_runtime.loop.team import ProjectTeam
from asf_project_runtime.settings import DEFAULT_DRAFT_TIMEOUT, requirements_draft_timeout
from asf_project_runtime.tools.outbox import Outbox
from asf_project_runtime.workgraph.base import Emitted, Event, NewEvent
from asf_project_runtime.workgraph.sqlite import SqliteWorkGraph
from conftest import DRAFT_TIMEOUT, FakeSandboxRunner, project_runtime_app, replying, tool_registry
from fastapi.testclient import TestClient
from pydantic import JsonValue
from pydantic_ai.messages import (
    ModelMessage,
    RetryPromptPart,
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


def member(number: int, name: str, role: str, tools: list[str]) -> dict[str, Any]:
    # The role doubles as the system prompt, so the scripted model knows whose run it is in.
    return {
        "id": f"00000000-0000-4000-8000-00000000000{number}",
        "agent_key": role,
        "name": name,
        "system_prompt": role,
        "tools": tools,
        "capabilities": [],
        "skills": [],
        "permission_policy": "read_only",
    }


ARCHITECT_TOOLS = ["submit_design", "finalize_design", "answer_escalation", "raise_escalation"]
TEAM = [
    member(1, "architect-1", "architect", ARCHITECT_TOOLS),
    member(2, "challenger", "challenger", ["approve_design", "request_design_changes"]),
    member(3, "product-manager-1", "product-manager", ["answer_escalation", "open_question"]),
    member(4, "manager-1", "manager", []),
]

# Whose run it is (its role) and the run's prompt; the tool call it makes, if any.
Script = Callable[[str, str], ToolCallPart | None]


def prompt_of(messages: list[ModelMessage]) -> str:
    return next(
        str(part.content) for m in messages for part in m.parts if isinstance(part, UserPromptPart)
    )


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


def engine(tmp_path: Path, script: Script) -> Engine:
    def reply(messages: list[ModelMessage], info: AgentInfo) -> str | ToolCallPart:
        if any(
            isinstance(part, ToolReturnPart | RetryPromptPart) for m in messages for part in m.parts
        ):
            return "Done."
        call = script(info.instructions or "", prompt_of(messages))
        return "Nothing to do." if call is None else call

    return Engine(
        replying(reply),
        tool_registry(tmp_path / "events.sqlite"),
        project_capabilities(FakeSandboxRunner(tmp_path)),
        SqliteConversationStore(database=tmp_path / "conversations.sqlite"),
    )


@asynccontextmanager
async def project(
    tmp_path: Path, script: Script, team: Sequence[dict[str, Any]] = TEAM
) -> AsyncIterator[SqliteWorkGraph]:
    definitions = tmp_path / "agents.yaml"
    definitions.write_text(yaml.safe_dump(list(team)))
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    registry = AgentRegistry(definitions, engine(tmp_path, script))
    supervisor = Supervisor(graph, event_catalog(), ProjectTeam(registry, graph), max_runs=1)
    async with supervisor.running():
        await supervisor.emit([Emitted("pm.requirements.finalized")], "product-manager-1")
        yield graph


async def wait_for(graph: SqliteWorkGraph, event_type: str) -> list[Event]:
    async with asyncio.timeout(5):
        while not (found := await graph.find(types=[event_type])):
            await asyncio.sleep(0.01)
    return found


async def test_the_design_goes_through_review_until_it_is_finalized(tmp_path: Path) -> None:
    async with project(tmp_path, design_loop) as graph:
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

    async with project(tmp_path, record) as graph:
        await wait_for(graph, "architect.design.finalized")
    first, second = prompts
    assert '"commit": "c1"' in first
    assert "Your earlier result" not in first
    assert "Your earlier result in this work: challenger.design.changes_requested" in second
    assert '"response": "Fixed."' in second


async def test_an_escalation_to_a_role_reaches_the_agent_in_that_role(tmp_path: Path) -> None:
    def escalate(role: str, prompt: str) -> ToolCallPart | None:
        if role == "architect" and "pm.requirements.finalized" in prompt:
            return ToolCallPart("raise_escalation", {"to": "product-manager", "question": "Who?"})
        if role == "product-manager":
            event_id = int(prompt.split("Event ")[1].split(" ")[0])
            return ToolCallPart("answer_escalation", {"escalation_id": event_id, "answer": "All."})
        return None

    async with project(tmp_path, escalate) as graph:
        (answer,) = await wait_for(graph, "any.escalation.answered")
    (raised,) = await graph.find(types=["any.escalation.raised"])
    assert (raised.handler, answer.handler) == ("product-manager-1", "architect-1")


async def test_an_escalation_to_an_agent_the_project_lacks_fails_the_run(tmp_path: Path) -> None:
    def escalate(role: str, _prompt: str) -> ToolCallPart | None:
        if role == "architect":
            return ToolCallPart("raise_escalation", {"to": "accountant", "question": "Cost?"})
        return None

    async with project(tmp_path, escalate) as graph:
        async with asyncio.timeout(5):
            while (await graph.find(types=["pm.requirements.finalized"]))[0].not_before is None:
                await asyncio.sleep(0.01)
    assert await graph.find(types=["any.escalation.raised"]) == []


def pm(tmp_path: Path, script: Script) -> ServedAgent:
    definition = member(
        3,
        "product-manager-1",
        "product-manager",
        [
            "record_requirements_draft",
            "finalize_requirements",
            "open_question",
            "list_open_questions",
            "resolve_question",
        ],
    )
    return ServedAgent(PublishedAgent.model_validate(definition), engine(tmp_path, script))


async def run(agent: ServedAgent, outbox: Outbox, run_id: str = "r1") -> None:
    request = RunRequest(
        conversation_id=run_id, run_id=run_id, parent_run_id=None, prompt="Go.", outbox=outbox
    )
    async for _ in await agent.start_run(request):
        pass


async def test_a_draft_waits_the_projects_timeout(tmp_path: Path) -> None:
    outbox = Outbox()
    before = datetime.now(UTC)
    await run(
        pm(tmp_path, lambda *_: ToolCallPart("record_requirements_draft", REQUIREMENTS)), outbox
    )
    (draft,) = outbox.emitted
    assert (draft.type, draft.payload, outbox.saved) == (
        "pm.requirements.drafted",
        REQUIREMENTS,
        True,
    )
    assert draft.not_before is not None
    assert before + DRAFT_TIMEOUT <= draft.not_before <= datetime.now(UTC) + DRAFT_TIMEOUT


async def test_the_user_confirming_finalizes_the_requirements(tmp_path: Path) -> None:
    outbox = Outbox()
    await run(pm(tmp_path, lambda *_: ToolCallPart("finalize_requirements", REQUIREMENTS)), outbox)
    assert [(e.type, e.payload, e.not_before) for e in outbox.emitted] == [
        ("pm.requirements.finalized", REQUIREMENTS, None)
    ]


def opened(question: str, provisional_answer: str | None) -> NewEvent:
    payload: dict[str, JsonValue] = {"question": question, "provisional_answer": provisional_answer}
    return NewEvent("pm.question.opened", "product-manager-1", payload=payload)


async def test_an_open_question_is_kept_until_it_is_resolved(tmp_path: Path) -> None:
    ask = {"question": "Guests?", "provisional_answer": "Not for now."}
    asked = Outbox()
    await run(pm(tmp_path, lambda *_: ToolCallPart("open_question", ask)), asked)
    assert [(e.type, e.payload) for e in asked.emitted] == [("pm.question.opened", ask)]
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    (question,) = await graph.append([opened("Guests?", "Not for now.")])
    answer = {"question_id": question.id, "answer": "Yes, one."}
    resolved = Outbox()
    await run(pm(tmp_path, lambda *_: ToolCallPart("resolve_question", answer)), resolved, "r2")
    assert [(e.type, e.payload) for e in resolved.emitted] == [("pm.question.resolved", answer)]


async def test_only_an_open_question_can_be_resolved(tmp_path: Path) -> None:
    answer = {"question_id": 7, "answer": "Yes."}
    outbox = Outbox()
    await run(pm(tmp_path, lambda *_: ToolCallPart("resolve_question", answer)), outbox)
    assert outbox.emitted == []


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
    assert requirements_draft_timeout(None) == DEFAULT_DRAFT_TIMEOUT
