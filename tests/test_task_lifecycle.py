"""A task goes from the plan through its build and reviews to main, as the board shows it."""

import asyncio
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from asf_contracts.agents import PublishedAgent
from asf_project_runtime.agents.agent_registry import AgentRegistry
from asf_project_runtime.engine.engine import Engine, build_agent
from asf_project_runtime.loop.catalog import event_catalog
from asf_project_runtime.loop.supervisor import Supervisor
from asf_project_runtime.loop.team import ProjectTeam
from asf_project_runtime.repository.files import FileRepositoryStore
from asf_project_runtime.run_work import RunWork
from asf_project_runtime.tools.board import board
from asf_project_runtime.workgraph.base import Emitted, Event, NewEvent
from asf_project_runtime.workgraph.sqlite import SqliteWorkGraph
from conftest import capabilities_in, project_runtime_app, replying, scripted, tool_registry
from fastapi.testclient import TestClient
from pydantic import JsonValue
from pydantic_ai.messages import ModelMessage, ToolCallPart, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo
from pydantic_ai_harness.conversation_store import SqliteConversationStore

TASK = {
    "title": "Book a court",
    "description": "The booking form.",
    "acceptance_criteria": ["A member books a free court (B-FR-001)."],
    "requirement_ids": ["B-FR-001"],
}
HIGH = {"severity": "high", "where": "form.py", "problem": "No check.", "fix": "Check it."}
REVIEW = {"summary": "The form.", "requirement_ids": ["B-FR-001"], "checks": []}


def member(number: int, role: str, tools: list[str], capabilities: list[str]) -> dict[str, Any]:
    # The role is the system prompt, the instructions' first line, so the script knows whose run
    # it is in.
    return {
        "id": f"00000000-0000-4000-8000-00000000000{number}",
        "agent_key": role,
        "name": f"{role}-1",
        "system_prompt": role,
        "tools": tools,
        "capabilities": capabilities,
        "skills": [],
        "permission_policy": "read_only",
    }


TEAM = [
    member(1, "manager", ["list_tasks", "create_task", "assign_task", "complete_plan"], []),
    member(2, "developer", ["submit_for_review", "complete_task", "block_task"], ["code_write"]),
    member(3, "architect", ["approve_task", "request_task_changes"], ["code_read"]),
    member(4, "qa", ["approve_task", "request_task_changes"], ["code_read"]),
]


def shell(command: str) -> ToolCallPart:
    return ToolCallPart("shell", {"command": command})


def lifecycle(role: str, prompt: str, results: list[str]) -> ToolCallPart:
    """The team's calls: the architect sends the first change back, everything else passes."""
    if role == "manager":
        return manager(prompt, results)
    if role == "developer":
        return developer(prompt, results)
    if role == "architect" and "Your earlier result" not in prompt:
        return ToolCallPart("request_task_changes", {"findings": [HIGH]})
    return ToolCallPart("approve_task", {"suggestions": []})


def manager(prompt: str, results: list[str]) -> ToolCallPart:
    if "architect.design.finalized" not in prompt:
        return ToolCallPart("complete_plan", {})
    if not results:
        return ToolCallPart("create_task", {"task": TASK})
    task_id = re.findall(r"`(\w+)`", results[0])[0]
    return ToolCallPart("assign_task", {"task_id": task_id, "assignee": "developer"})


def developer(prompt: str, results: list[str]) -> ToolCallPart:
    if "qa.task.approved" in prompt:
        return ToolCallPart("complete_task", {})
    if results:
        return ToolCallPart("submit_for_review", REVIEW)
    name = "fix" if "changes_requested" in prompt else "form"
    return shell(f"printf {name} > {name}.py && git add -A && git commit -qm {name}")


Script = Callable[[str, str, list[str]], ToolCallPart | None]


def engine(tmp_path: Path, script: Script) -> Engine:
    def reply(messages: list[ModelMessage], info: AgentInfo) -> str | ToolCallPart:
        parts = [part for m in messages for part in m.parts]
        prompt = next(str(p.content) for p in parts if isinstance(p, UserPromptPart))
        results = [str(p.content) for p in parts if isinstance(p, ToolReturnPart) and not p.retry]
        if any("Make no more tool calls" in r for r in results):
            return "Done."
        call = script((info.instructions or "").splitlines()[0], prompt, results)
        return "Nothing to do." if call is None else call

    return Engine(
        replying(reply),
        tool_registry(tmp_path / "events.sqlite"),
        capabilities_in(tmp_path),
        SqliteConversationStore(database=tmp_path / "conversations.sqlite"),
    )


async def wait_for(graph: SqliteWorkGraph, event_type: str) -> Event:
    async with asyncio.timeout(15):
        while not (found := await graph.find(types=[event_type])):
            await asyncio.sleep(0.01)
    return found[0]


async def test_a_task_is_built_reviewed_merged_and_done(tmp_path: Path) -> None:
    definitions = tmp_path / "agents.yaml"
    definitions.write_text(yaml.safe_dump(TEAM))
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    registry = AgentRegistry(definitions, engine(tmp_path, lifecycle))
    supervisor = Supervisor(graph, event_catalog(), ProjectTeam(registry, graph), max_runs=1)
    async with supervisor.running():
        await supervisor.emit([Emitted("architect.design.finalized")], "architect-1")
        await wait_for(graph, "manager.plan.completed")
    assert [e.type for e in await graph.find()] == [
        "architect.design.finalized",
        "manager.task.created",
        "manager.task.assigned",
        "developer.task.ready_for_review",
        "architect.task.changes_requested",
        "developer.task.ready_for_review",
        "architect.task.approved",
        "qa.task.approved",
        "developer.task.completed",
        "manager.plan.completed",
    ]
    (task,) = await board(graph)
    assert (task.title, task.status, task.assignee) == ("Book a court", "done", None)
    store = FileRepositoryStore(tmp_path / "repository")
    completed = await wait_for(graph, "developer.task.completed")
    assert await store.head("main") == completed.payload["commit"]
    assert await store.head(f"task/{task.id}") is None


def agent_with(tool: str) -> dict[str, Any]:
    return member(5, "someone", [tool], [])


async def run_alone(tmp_path: Path, tool: str, call: ToolCallPart, work: RunWork) -> None:
    agent = PublishedAgent.model_validate(agent_with(tool))
    built = build_agent(
        scripted([call], "Done."),
        tool_registry(tmp_path / "events.sqlite"),
        capabilities_in(tmp_path),
        agent,
        attended=False,
    )
    await built.run("Go.", deps=work)


def on(event_type: str, payload: dict[str, Any], task: str = "t1") -> RunWork:
    event = Event(
        id=99,
        type=event_type,
        status="running",
        emitted_by="qa-1",
        handler="developer-1",
        priority=3,
        task=task,
        payload=payload,
        not_before=None,
        created_at=datetime.now(UTC),
    )
    return RunWork(event=event, resolve=lambda name: f"{name}-1")


def new(event_type: str, task: str, handler: str | None = None, **payload: JsonValue) -> NewEvent:
    return NewEvent(event_type, "manager-1", handler, task=task, payload=payload)


async def test_a_task_completes_only_on_the_commit_both_reviewers_approved(tmp_path: Path) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    await graph.append([new("architect.task.approved", "t1", commit="a" * 40)])
    differing = on("qa.task.approved", {"commit": "b" * 40})
    await run_alone(tmp_path, "complete_task", ToolCallPart("complete_task", {}), differing)
    assert differing.emitted == []
    same = on("qa.task.approved", {"commit": "a" * 40})
    await run_alone(tmp_path, "complete_task", ToolCallPart("complete_task", {}), same)
    assert [e.type for e in same.emitted] == ["developer.task.completed"]


async def test_a_developer_holds_one_task_at_a_time(tmp_path: Path) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    await graph.append(
        [
            new("manager.task.created", "t1", **TASK),
            new("manager.task.created", "t2", **TASK),
            new("manager.task.assigned", "t1", "developer-1", assignee="developer-1"),
        ]
    )
    work = on("developer.task.completed", {}, task="t0")
    assign = ToolCallPart("assign_task", {"task_id": "t2", "assignee": "developer"})
    await run_alone(tmp_path, "assign_task", assign, work)
    assert work.emitted == []


async def test_the_board_shows_each_task_as_its_events_left_it(tmp_path: Path) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    events = await graph.append(
        [
            new("manager.task.created", "t1", **TASK),
            new("manager.task.created", "t2", **TASK),
            new("manager.task.created", "t3", **TASK),
            new("manager.task.created", "t4", **TASK),
            new("manager.task.assigned", "t1", "developer-1", assignee="developer-1"),
            new("manager.task.assigned", "t2", "developer-2", assignee="developer-2"),
            new("developer.task.blocked", "t3", reason="No API key."),
            new("manager.task.deleted", "t4"),
        ]
    )
    await graph.start(events[5].id)
    tasks = {t.id: (t.status, t.assignee, t.blocked_reason) for t in await board(graph)}
    assert tasks == {
        "t1": ("to_do", "developer-1", None),
        "t2": ("in_progress", "developer-2", None),
        "t3": ("blocked", None, "No API key."),
    }
    await graph.append([new("manager.task.updated", "t3", **{**TASK, "title": "Pay"})])
    (_, _, again) = await board(graph)
    assert (again.status, again.title, again.blocked_reason) == ("to_do", "Pay", None)

    with TestClient(project_runtime_app()) as client:
        listed = client.get("/public/tasks").json()["items"]
        one = client.get("/public/tasks/t3")
        missing = client.get("/public/tasks/t4")
    assert [t["id"] for t in listed] == ["t1", "t2", "t3"]
    assert one.json()["title"] == "Pay"
    assert missing.status_code == 404


async def test_an_escalation_about_a_deleted_task_keeps_nobody_waiting(tmp_path: Path) -> None:
    def script(role: str, _prompt: str, _results: list[str]) -> ToolCallPart | None:
        if role == "developer":
            return ToolCallPart("block_task", {"reason": "Nothing to build."})
        return None

    definitions = tmp_path / "agents.yaml"
    definitions.write_text(yaml.safe_dump(TEAM))
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    registry = AgentRegistry(definitions, engine(tmp_path, script))
    supervisor = Supervisor(graph, event_catalog(), ProjectTeam(registry, graph), max_runs=1)
    asked = {"to": "architect", "question": "Which API?"}
    await supervisor.emit([Emitted("manager.task.created", task="t1", payload=TASK)], "manager-1")
    await supervisor.emit(
        [Emitted("any.escalation.raised", task="t1", payload=asked)], "developer-1"
    )
    await supervisor.emit([Emitted("manager.task.deleted", task="t1")], "manager-1")
    assigned = Emitted("manager.task.assigned", task="t2", payload={"assignee": "developer-1"})
    await supervisor.emit([assigned], "manager-1")
    async with supervisor.running():
        await wait_for(graph, "developer.task.blocked")
