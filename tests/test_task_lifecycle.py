"""A task goes from the plan through its build and reviews to main, as the board shows it."""

import asyncio
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from asf_contracts.agents import PublishedAgent
from asf_project_runtime.agents.agent_registry import AgentRegistry
from asf_project_runtime.capabilities.errors import SandboxLostError
from asf_project_runtime.engine.engine import Engine, build_agent
from asf_project_runtime.loop.catalog import Schedule, event_catalog
from asf_project_runtime.loop.errors import InvalidOutcomeError
from asf_project_runtime.loop.handler import AgentFaultError, Handler
from asf_project_runtime.loop.rules import give_up
from asf_project_runtime.loop.supervisor import Supervisor
from asf_project_runtime.loop.team import EARLIER_FAILURE, TOOLS_MISUSED, ProjectTeam
from asf_project_runtime.repository.files import FileRepositoryStore
from asf_project_runtime.run_work import (
    ANSWER_FIRST,
    ESCALATION_ADVICE,
    OR_ASK_FIRST,
    RELAY_DEFERRAL,
    RunWork,
)
from asf_project_runtime.sandboxes.errors import SandboxStoppedAnsweringError
from asf_project_runtime.tools.design import NOT_ON_REVIEW, NOT_TO_REOPEN
from asf_project_runtime.tools.escalations import PASSED_ON_ONCE
from asf_project_runtime.tools.findings import Finding, checked_findings, checked_suggestions
from asf_project_runtime.tools.planning import NOT_TO_REOPEN as NOT_TO_REOPEN_PLAN
from asf_project_runtime.workgraph.base import Emitted, Event, NewEvent
from asf_project_runtime.workgraph.board import board
from asf_project_runtime.workgraph.sqlite import SqliteWorkGraph
from conftest import (
    ClosingLocalWorkspace,
    FakeSandboxRunner,
    capabilities_in,
    project_runtime_app,
    replying,
    scripted,
    tool_registry,
)
from fastapi.testclient import TestClient
from pydantic import JsonValue
from pydantic_ai import ModelRetry
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import (
    ModelMessage,
    RetryPromptPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import UsageLimits
from pydantic_ai.workspaces import (
    WorkspaceError,
    WorkspaceRef,
)
from pydantic_ai_harness.conversation_store import SqliteConversationStore
from pydantic_ai_harness.wrap_up_at_limits import wrapped_up_by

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


ASKING = ["raise_escalation"]
ANSWERING = ["answer_escalation", "raise_escalation"]
TEAM = [
    member(
        1,
        "manager",
        ["list_tasks", "create_task", "assign_task", "complete_plan", "reopen_plan", *ANSWERING],
        [],
    ),
    member(
        2,
        "developer",
        ["submit_for_review", "complete_task", "block_task", *ASKING],
        ["code_write"],
    ),
    member(
        3,
        "architect",
        ["approve_task", "request_task_changes", "reopen_design", "keep_design", *ANSWERING],
        ["code_read"],
    ),
    member(
        4,
        "qa",
        ["approve_task", "request_task_changes", "report_task_blocker", *ASKING],
        ["code_read"],
    ),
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
    prompts: list[str] = []

    def recorded(role: str, prompt: str, results: list[str]) -> ToolCallPart:
        prompts.append(prompt)
        return lifecycle(role, prompt, results)

    registry = AgentRegistry(definitions, engine(tmp_path, recorded))
    supervisor = Supervisor(graph, event_catalog(), ProjectTeam(registry, graph), max_runs=1)
    async with supervisor.running():
        await supervisor.emit([Emitted("architect.design.finalized")], "architect-1")
        await wait_for(graph, "manager.plan.checked")
    assigned = next(p for p in prompts if "manager.task.assigned" in p)
    assert all(f'"{name}": {json.dumps(value)}' in assigned for name, value in TASK.items())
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
        "manager.plan.checked",
    ]
    (task,) = await board(graph)
    assert (task.title, task.status, task.assignee) == ("Book a court", "done", None)
    store = FileRepositoryStore(tmp_path / "repository")
    completed = await wait_for(graph, "developer.task.completed")
    assert await store.head("main") == completed.payload["commit"]
    assert await store.head(f"task/{task.id}") is None


async def run_alone(
    tmp_path: Path, tools: list[str], steps: list[ToolCallPart], work: RunWork
) -> list[str]:
    """The run's tool results, retries included; with code_write, as the developer."""
    agent = PublishedAgent.model_validate(member(2, "developer", tools, ["code_write"]))
    built = build_agent(
        scripted(steps, "Done."),
        tool_registry(tmp_path / "events.sqlite"),
        capabilities_in(tmp_path),
        agent,
        attended=False,
    )
    result = await built.run("Go.", deps=work)
    parts = [part for message in result.all_messages() for part in message.parts]
    return [str(p.content) for p in parts if isinstance(p, ToolReturnPart | RetryPromptPart)]


def on(
    event_type: str, payload: dict[str, Any], task: str | None = "t1", emitted_by: str = "qa-1"
) -> RunWork:
    event = Event(
        id=99,
        type=event_type,
        status="running",
        emitted_by=emitted_by,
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


def commit(name: str) -> ToolCallPart:
    return shell(f"printf {name} > {name}.py && git add -A && git commit -qm {name}")


async def test_a_task_merges_only_its_approved_commit_built_on_main(tmp_path: Path) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    store = FileRepositoryStore(tmp_path / "repository")
    tools = ["submit_for_review", "complete_task"]
    await run_alone(tmp_path, tools, [commit("base")], on("pm.requirements.finalized", {}, None))
    built = on("manager.task.assigned", {})
    await run_alone(
        tmp_path, tools, [commit("form"), ToolCallPart("submit_for_review", REVIEW)], built
    )
    await run_alone(tmp_path, tools, [commit("docs")], on("pm.requirements.finalized", {}, None))

    approved = built.emitted[0].payload["commit"]
    await graph.append([new("architect.task.approved", "t1", commit=approved)])
    complete = ToolCallPart("complete_task", {})
    behind = on("qa.task.approved", {"commit": approved})
    resubmit = [
        shell("git merge -q --no-edit origin/main"),
        ToolCallPart("submit_for_review", REVIEW),
    ]
    results = await run_alone(tmp_path, tools, [complete, *resubmit], behind)
    assert "Main moved on" in results[0]
    merged = behind.emitted[0].payload["commit"]
    assert isinstance(merged, str)

    await graph.append([new("architect.task.approved", "t1", commit=merged)])
    done = on("qa.task.approved", {"commit": merged})
    reset = shell(f"git reset -q --hard {merged}")
    results = await run_alone(tmp_path, tools, [commit("late"), complete, reset, complete], done)
    assert "isn't the approved commit" in results[1]
    assert [e.type for e in done.emitted] == ["developer.task.completed"]
    assert await store.head("main") == merged
    assert await store.head("task/t1") is None


async def test_main_stays_put_when_the_run_ended_with_another_result(tmp_path: Path) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    store = FileRepositoryStore(tmp_path / "repository")
    tools = ["submit_for_review", "complete_task", "block_task"]
    built = on("manager.task.assigned", {})
    await run_alone(
        tmp_path, tools, [commit("form"), ToolCallPart("submit_for_review", REVIEW)], built
    )
    approved = built.emitted[0].payload["commit"]
    await graph.append([new("architect.task.approved", "t1", commit=approved)])
    work = on("qa.task.approved", {"commit": approved})
    block = ToolCallPart("block_task", {"reason": "No API key."})
    await run_alone(tmp_path, tools, [block, ToolCallPart("complete_task", {})], work)
    assert [e.type for e in work.emitted] == ["developer.task.blocked"]
    assert await store.head("main") is None
    assert await store.head("task/t1") == approved


async def test_a_task_completes_only_on_the_commit_both_reviewers_approved(tmp_path: Path) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    await graph.append([new("architect.task.approved", "t1", commit="a" * 40)])
    differing = on("qa.task.approved", {"commit": "b" * 40})
    complete = [ToolCallPart("complete_task", {})]
    results = await run_alone(tmp_path, ["complete_task"], complete, differing)
    assert differing.emitted == []
    assert "didn't approve the commit QA approved" in results[0]


def plan(*steps: tuple[str, dict[str, Any]]) -> list[ToolCallPart]:
    return [ToolCallPart(name, args) for name, args in steps]


@pytest.mark.parametrize(
    ("developer_on_t1", "steps", "emitted", "refusal"),
    [
        pytest.param(
            False,
            plan(
                ("update_task", {"task_id": "t3", "task": TASK}),
                ("assign_task", {"task_id": "t3", "assignee": "developer"}),
            ),
            ["manager.task.updated", "manager.task.assigned"],
            None,
            id="a-blocked-task-updated-then-assigned",
        ),
        pytest.param(
            True,
            plan(
                ("delete_task", {"task_id": "t1"}),
                ("assign_task", {"task_id": "t2", "assignee": "developer"}),
            ),
            ["manager.task.deleted", "manager.task.assigned"],
            None,
            id="the-developers-task-deleted-then-another-assigned",
        ),
        pytest.param(
            True,
            plan(
                ("assign_task", {"task_id": "t2", "assignee": "developer"}), ("complete_plan", {})
            ),
            ["manager.plan.checked"],
            "is still on task `t1`",
            id="the-developer-busy-so-the-plan-waits",
        ),
        pytest.param(
            True,
            plan(
                ("delete_task", {"task_id": "t1"}),
                ("delete_task", {"task_id": "t3"}),
                ("complete_plan", {}),
            ),
            ["manager.task.deleted", "manager.task.deleted"],
            "assign it with `assign_task`",
            id="nobody-on-a-task-none-blocked-and-one-to-do",
        ),
        pytest.param(
            False,
            plan(("complete_plan", {}), ("complete_plan", {})),
            ["manager.plan.checked"],
            "If it waits for blocked task `t3`, call `complete_plan` again.",
            id="the-rest-wait-for-a-blocked-task-asked-once",
        ),
    ],
)
async def test_the_manager_plans_on_the_board_with_its_own_changes(
    tmp_path: Path,
    developer_on_t1: bool,
    steps: list[ToolCallPart],
    emitted: list[str],
    refusal: str | None,
) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    await graph.append(
        [
            new("manager.task.created", "t1", **TASK),
            new("manager.task.created", "t2", **TASK),
            new("manager.task.created", "t3", **TASK),
            new("manager.task.assigned", "t3", "developer-1", assignee="developer-1"),
            new("developer.task.blocked", "t3", reason="Needs a design change."),
        ]
    )
    if developer_on_t1:
        await graph.append(
            [new("manager.task.assigned", "t1", "developer-1", assignee="developer-1")]
        )
    tools = ["update_task", "delete_task", "assign_task", "complete_plan"]
    work = on("developer.task.blocked", {}, task="t3")
    results = await run_alone(tmp_path, tools, steps, work)
    assert [e.type for e in work.emitted] == emitted
    assert refusal is None or any(refusal in result for result in results)


async def test_a_review_goes_on_after_an_answer_to_its_question(tmp_path: Path) -> None:
    handed_in: dict[str, JsonValue] = {**REVIEW, "commit": "a" * 40}
    asked_on: dict[str, JsonValue] = {
        "type": "developer.task.ready_for_review",
        "payload": handed_in,
        "id": 1,
    }
    work = on("any.escalation.answered", {"reply_to": 1, "answer": "Yes.", "asked_on": asked_on})
    approve = [ToolCallPart("approve_task", {"suggestions": []})]
    await run_alone(tmp_path, ["approve_task"], approve, work)
    (approval,) = work.emitted
    assert (approval.type, approval.task) == ("architect.task.approved", "t1")
    assert approval.payload["handed_in"] == handed_in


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


async def refuse(_outcome: Sequence[Emitted]) -> None:
    raise InvalidOutcomeError


def cut_off(messages: list[ModelMessage], _info: AgentInfo) -> ToolCallPart:
    if any(isinstance(part, ToolReturnPart) for message in messages for part in message.parts):
        raise ConnectionError
    return commit("form")


@pytest.mark.parametrize(
    ("model", "error"),
    [
        pytest.param(
            scripted([commit("form"), ToolCallPart("submit_for_review", REVIEW)], "Done."),
            InvalidOutcomeError,
            id="its-outcome-refused",
        ),
        pytest.param(
            scripted([commit("form")], "Done."), InvalidOutcomeError, id="ended-without-its-result"
        ),
        pytest.param(replying(cut_off), ConnectionError, id="cut-off-after-its-commit"),
    ],
)
async def test_a_run_that_doesnt_finish_keeps_none_of_its_work(
    tmp_path: Path, model: FunctionModel, error: type[Exception]
) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    agent = PublishedAgent.model_validate(
        member(2, "developer", ["submit_for_review"], ["code_write"])
    )
    built = build_agent(
        model,
        tool_registry(tmp_path / "events.sqlite"),
        capabilities_in(tmp_path),
        agent,
        attended=False,
    )
    with pytest.raises(error):
        await built.run("Go.", deps=replace(on("manager.task.assigned", {}), check_outcome=refuse))
    assert await store.head("task/t1") is None


class LosableSandbox(ClosingLocalWorkspace):
    def __init__(self, root: Path, closed: list[bool], lost: asyncio.Event) -> None:
        super().__init__(root, closed)
        self._lost = lost

    async def exists(self, path: str) -> bool:
        self._answer()
        return await super().exists(path)

    async def read_bytes(self, path: str) -> bytes:
        self._answer()
        return await super().read_bytes(path)

    def _answer(self) -> None:
        if self._lost.is_set():
            raise WorkspaceError(SandboxStoppedAnsweringError.detail)


@dataclass
class LosableSandboxRunner(FakeSandboxRunner):
    lost: asyncio.Event = field(default_factory=asyncio.Event)

    def workspace(self, last_used: WorkspaceRef | None) -> LosableSandbox:
        self.asked.append(last_used)
        self.root.mkdir(parents=True, exist_ok=True)
        return LosableSandbox(self.root, self.closed, self.lost)


async def test_a_run_ending_without_a_result_once_its_sandbox_is_lost_fails_for_the_sandbox(
    tmp_path: Path,
) -> None:
    runner = LosableSandboxRunner(tmp_path / "sandbox")

    def lose_it_then_stop(messages: list[ModelMessage], _info: AgentInfo) -> str | ToolCallPart:
        if len(messages) > 1:
            return "The sandbox wasn't available."
        runner.lost.set()
        return ToolCallPart("read_file", {"path": "README.md"})

    built = build_agent(
        replying(lose_it_then_stop),
        tool_registry(tmp_path / "events.sqlite"),
        capabilities_in(tmp_path, runner),
        PublishedAgent.model_validate(member(1, "manager", [], ["code_read"])),
        attended=False,
    )
    work = replace(on("architect.design.finalized", {}, None), check_outcome=refuse)
    with pytest.raises(SandboxLostError):
        await built.run("Go.", deps=work)


async def test_a_completion_run_again_after_its_merge_completes_on_main(tmp_path: Path) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    store = FileRepositoryStore(tmp_path / "repository")
    tools = ["submit_for_review", "complete_task"]
    built = on("manager.task.assigned", {})
    await run_alone(
        tmp_path, tools, [commit("form"), ToolCallPart("submit_for_review", REVIEW)], built
    )
    approved = built.emitted[0].payload["commit"]
    await graph.append([new("architect.task.approved", "t1", commit=approved)])
    complete = [ToolCallPart("complete_task", {})]
    await run_alone(tmp_path, tools, complete, on("qa.task.approved", {"commit": approved}))
    again = on("qa.task.approved", {"commit": approved})
    await run_alone(tmp_path, tools, complete, again)
    assert [e.type for e in again.emitted] == ["developer.task.completed"]
    assert await store.head("main") == approved


async def accept(_outcome: Sequence[Emitted]) -> None:
    pass


def developer_on_t1(tmp_path: Path, script: Script, prompts: list[str]) -> Handler:
    definitions = tmp_path / "agents.yaml"
    definitions.write_text(yaml.safe_dump(TEAM))

    def recorded(role: str, prompt: str, results: list[str]) -> ToolCallPart | None:
        prompts.append(prompt)
        return script(role, prompt, results)

    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    handler = ProjectTeam(AgentRegistry(definitions, engine(tmp_path, recorded)), graph).handler(
        "developer-1"
    )
    assert handler is not None
    return handler


async def assignment(tmp_path: Path) -> Event:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    (event,) = await graph.append([new("manager.task.assigned", "t1", "developer-1")])
    return event


async def test_an_agent_fault_fails_the_run_and_its_next_attempt_is_told_why(
    tmp_path: Path,
) -> None:
    prompts: list[str] = []
    handler = developer_on_t1(tmp_path, lambda *_: ToolCallPart("no_such_tool", {}), prompts)
    with pytest.raises(AgentFaultError) as failed:
        await handler.handle(await assignment(tmp_path), check_outcome=accept, last_failure="Oops.")
    assert failed.value.reason == TOOLS_MISUSED
    assert prompts[0].endswith(f"{EARLIER_FAILURE} Oops.")


async def test_an_outcome_the_loop_refuses_keeps_none_of_the_runs_work(tmp_path: Path) -> None:
    def build(_role: str, _prompt: str, results: list[str]) -> ToolCallPart:
        return ToolCallPart("submit_for_review", REVIEW) if results else commit("form")

    handler = developer_on_t1(tmp_path, build, [])
    with pytest.raises(InvalidOutcomeError):
        await handler.handle(await assignment(tmp_path), check_outcome=refuse, last_failure=None)
    assert await FileRepositoryStore(tmp_path / "repository").head("task/t1") is None


@pytest.mark.parametrize(
    ("agent", "step"),
    [
        pytest.param(
            member(2, "developer", ["submit_for_review"], ["code_write"]),
            shell("true"),
            id="working",
        ),
        pytest.param(
            member(1, "manager", ["create_task", "complete_plan"], ["code_read"]),
            ToolCallPart("create_task", {"task": TASK}),
            id="after-recording-events",
        ),
    ],
)
async def test_a_run_its_limits_wrapped_up_before_its_result_fails_for_its_limits(
    tmp_path: Path, agent: dict[str, Any], step: ToolCallPart
) -> None:
    def busy(messages: list[ModelMessage], _info: AgentInfo) -> str | ToolCallPart:
        return "Out of steps." if wrapped_up_by(messages) else step

    built = build_agent(
        replying(busy),
        tool_registry(tmp_path / "events.sqlite"),
        capabilities_in(tmp_path),
        PublishedAgent.model_validate(agent),
        attended=False,
    )
    work = replace(on("manager.task.assigned", {}), check_outcome=refuse)
    with pytest.raises(UsageLimitExceeded):
        await built.run("Go.", deps=work, usage_limits=UsageLimits(request_limit=3))


def arrived(prompt: str) -> str:
    """The type of the event a run is on, from its prompt's first line."""
    found = re.search(r"arrived for you: ([\w.]+),", prompt)
    assert found is not None
    return found.group(1)


# How each asker stops once its escalation is deferred.
BLOCKERS = {
    ("developer", "any.escalation.deferred"): "block_task",
    ("developer", "qa.task.blocked"): "block_task",
    ("qa", "any.escalation.deferred"): "report_task_blocker",
}


def escalating(asker: str, asked_on: str, *, defers: bool) -> Script:
    """The task's lifecycle, with the asker asking the architect once on `asked_on`."""

    def script(role: str, prompt: str, results: list[str]) -> ToolCallPart | None:
        event = arrived(prompt)
        if role == asker and event == asked_on:
            return ToolCallPart("raise_escalation", {"to": "architect", "question": "Which API?"})
        if role == "architect" and event == "any.escalation.raised":
            if defers:
                return ToolCallPart("reopen_design", {"reason": "The design must name the API."})
            return ToolCallPart("answer_escalation", {"answer": "REST."})
        if (blocker := BLOCKERS.get((role, event))) is not None:
            return ToolCallPart(blocker, {"reason": "The API waits for the design."})
        if event == "architect.design.reopened":
            return None
        return lifecycle(role, prompt, results)

    return script


async def assigned_to_the_team(
    tmp_path: Path, script: Script
) -> tuple[SqliteWorkGraph, Supervisor]:
    """The team, with task t1 created and assigned to its developer."""
    definitions = tmp_path / "agents.yaml"
    definitions.write_text(yaml.safe_dump(TEAM))
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    registry = AgentRegistry(definitions, engine(tmp_path, script))
    supervisor = Supervisor(graph, event_catalog(), ProjectTeam(registry, graph), max_runs=1)
    await supervisor.emit([Emitted("manager.task.created", task="t1", payload=TASK)], "manager-1")
    assigned = Emitted("manager.task.assigned", task="t1", payload={"assignee": "developer"})
    await supervisor.emit([assigned], "manager-1")
    return graph, supervisor


ASSIGNED = ["manager.task.created", "manager.task.assigned"]
REVIEWED = [
    *ASSIGNED,
    "developer.task.ready_for_review",
    "architect.task.changes_requested",
    "developer.task.ready_for_review",
    "architect.task.approved",
]
DEFERRED = ["any.escalation.raised", "any.escalation.deferred", "architect.design.reopened"]


@pytest.mark.parametrize(
    ("asker", "asked_on", "defers", "events"),
    [
        pytest.param(
            "developer",
            "manager.task.assigned",
            False,
            [
                *ASSIGNED,
                "any.escalation.raised",
                "any.escalation.answered",
                "developer.task.ready_for_review",
            ],
            id="developer-answered-goes-on",
        ),
        pytest.param(
            "developer",
            "manager.task.assigned",
            True,
            [*ASSIGNED, *DEFERRED, "developer.task.blocked"],
            id="developer-deferred-blocks-the-task",
        ),
        pytest.param(
            "qa",
            "architect.task.approved",
            False,
            [*REVIEWED, "any.escalation.raised", "any.escalation.answered", "qa.task.approved"],
            id="qa-answered-goes-on",
        ),
        pytest.param(
            "qa",
            "architect.task.approved",
            True,
            [*REVIEWED, *DEFERRED, "qa.task.blocked", "developer.task.blocked"],
            id="qa-deferred-blocks-its-review-then-the-task",
        ),
    ],
)
async def test_an_escalation_to_the_architect_is_answered_or_deferred(
    tmp_path: Path, asker: str, asked_on: str, *, defers: bool, events: list[str]
) -> None:
    script = escalating(asker, asked_on, defers=defers)
    graph, supervisor = await assigned_to_the_team(tmp_path, script)
    async with supervisor.running():
        await wait_for(graph, events[-1])
    types = [e.type for e in await graph.find()]
    assert types[: len(events)] == events
    if defers:
        (reopened,) = await graph.find(types=["architect.design.reopened"])
        assert reopened.handler == "architect-1"
        (blocked,) = await graph.find(types=["developer.task.blocked"])
        assert blocked.payload["reason"] == "The API waits for the design."


def through_the_manager(*, architect_defers: bool) -> Script:
    """The developer asks the manager, who asks the architect before it replies."""
    architect = (
        ToolCallPart("reopen_design", {"reason": "Search needs a design."})
        if architect_defers
        else ToolCallPart("answer_escalation", {"answer": "No."})
    )
    replies = {
        ("developer", "manager.task.assigned"): ToolCallPart(
            "raise_escalation", {"to": "manager", "question": "Search?"}
        ),
        ("manager", "any.escalation.raised"): ToolCallPart(
            "raise_escalation", {"to": "architect", "question": "Does the design cover search?"}
        ),
        ("architect", "any.escalation.raised"): architect,
        ("manager", "any.escalation.answered"): ToolCallPart(
            "answer_escalation", {"answer": "Not in this task."}
        ),
        ("manager", "any.escalation.deferred"): ToolCallPart(
            "reopen_plan", {"reason": "Search needs a design."}
        ),
        ("developer", "any.escalation.deferred"): ToolCallPart(
            "block_task", {"reason": "Search needs a design."}
        ),
    }

    def script(role: str, prompt: str, results: list[str]) -> ToolCallPart | None:
        event = arrived(prompt)
        if role == "developer" and event == "any.escalation.answered":
            return developer(prompt, results)
        return replies.get((role, event))

    return script


async def test_an_answer_passed_on_reaches_the_first_asker_with_its_work(tmp_path: Path) -> None:
    graph, supervisor = await assigned_to_the_team(
        tmp_path, through_the_manager(architect_defers=False)
    )
    async with supervisor.running():
        await wait_for(graph, "developer.task.ready_for_review")
    (assignment,) = await graph.find(types=["manager.task.assigned"])
    to_manager, to_architect = await graph.find(types=["any.escalation.raised"])
    to_manager_answer, to_developer_answer = await graph.find(types=["any.escalation.answered"])
    assert (to_manager.handler, to_architect.handler) == ("manager-1", "architect-1")
    assert (to_manager_answer.handler, to_manager_answer.payload["reply_to"]) == (
        "manager-1",
        to_architect.id,
    )
    assert (to_developer_answer.handler, to_developer_answer.payload["reply_to"]) == (
        "developer-1",
        to_manager.id,
    )
    asked_on = to_developer_answer.payload["asked_on"]
    assert isinstance(asked_on, dict)
    assert (asked_on["type"], asked_on["id"]) == ("manager.task.assigned", assignment.id)


async def test_a_deferral_passed_on_blocks_the_first_askers_task(tmp_path: Path) -> None:
    graph, supervisor = await assigned_to_the_team(
        tmp_path, through_the_manager(architect_defers=True)
    )
    async with supervisor.running():
        await wait_for(graph, "developer.task.blocked")
    to_manager, _ = await graph.find(types=["any.escalation.raised"])
    to_manager_deferral, to_developer_deferral = await graph.find(types=["any.escalation.deferred"])
    assert (to_manager_deferral.handler, to_developer_deferral.handler) == (
        "manager-1",
        "developer-1",
    )
    assert to_developer_deferral.payload["reply_to"] == to_manager.id
    (reopened,) = await graph.find(types=["manager.plan.reopened"])
    assert reopened.handler == "manager-1"


def test_giving_up_on_a_reply_answers_the_escalation_it_was_asked_on() -> None:
    first_work: dict[str, JsonValue] = {"type": "manager.task.assigned", "payload": {}, "id": 4}
    asked_on: dict[str, JsonValue] = {
        "type": "any.escalation.raised",
        "payload": {"to": "manager", "question": "Search?", "asked_on": first_work},
        "id": 5,
    }
    reply = on("any.escalation.answered", {"reply_to": 6, "answer": "No.", "asked_on": asked_on})
    assert reply.event is not None
    (answer,) = give_up(reply.event, "manager-1", ["broke"])
    assert answer.type == "any.escalation.answered"
    assert (answer.payload["reply_to"], answer.payload["asked_on"]) == (5, first_work)


@pytest.mark.parametrize(
    ("earlier", "refused"),
    [
        pytest.param(["challenger.design.changes_requested"] * 2, False, id="under-the-cap"),
        pytest.param(["challenger.design.changes_requested"] * 3, True, id="at-the-cap"),
        pytest.param(
            [*["challenger.design.changes_requested"] * 3, "architect.design.finalized"],
            False,
            id="counted-again-after-finalizing",
        ),
        pytest.param(
            [*["challenger.design.changes_requested"] * 3, "pm.requirements.finalized"],
            False,
            id="counted-again-after-new-requirements",
        ),
    ],
)
async def test_a_design_goes_to_review_a_few_times_at_most(
    tmp_path: Path, earlier: list[str], *, refused: bool
) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    await graph.append([NewEvent(type_, "architect-1", None) for type_ in earlier])
    work = on("challenger.design.changes_requested", {}, None)
    submit = [ToolCallPart("submit_design", {"document": "docs/design/booking.md"})]
    results = await run_alone(tmp_path, ["submit_design"], submit, work)
    assert [e.type for e in work.emitted] == ([] if refused else ["architect.design.drafted"])
    assert refused == any("goes to review no more" in result for result in results)


@pytest.mark.parametrize(
    ("earlier", "refused"),
    [
        pytest.param(["developer.task.ready_for_review"] * 4, False, id="under-the-cap"),
        pytest.param(["developer.task.ready_for_review"] * 5, True, id="at-the-cap"),
        pytest.param(
            [*["developer.task.ready_for_review"] * 5, "manager.task.assigned"],
            False,
            id="counted-again-after-assigning",
        ),
    ],
)
async def test_a_task_goes_to_review_a_few_times_at_most(
    tmp_path: Path, earlier: list[str], *, refused: bool
) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    await graph.append(
        [
            new("manager.task.assigned", "t1", "developer-1", assignee="developer-1"),
            *[new(type_, "t1") for type_ in earlier],
        ]
    )
    work = on("architect.task.changes_requested", {})
    steps = [commit("fix"), ToolCallPart("submit_for_review", REVIEW)]
    results = await run_alone(tmp_path, ["submit_for_review", "block_task"], steps, work)
    assert [e.type for e in work.emitted] == (
        [] if refused else ["developer.task.ready_for_review"]
    )
    assert refused == any("goes to review no more" in result for result in results)


@pytest.mark.parametrize(
    ("step", "emitted"),
    [
        pytest.param(
            ToolCallPart("keep_design", {"summary": "Still simple."}),
            ["architect.design.kept"],
            id="no-change",
        ),
        pytest.param(
            ToolCallPart("reopen_design", {"reason": "Two modules parse dates."}),
            ["architect.design.reopened"],
            id="design-reopened",
        ),
    ],
)
async def test_an_architecture_review_ends_with_the_design_kept_or_reopened(
    tmp_path: Path, step: ToolCallPart, emitted: list[str]
) -> None:
    work = on("schedule.architecture.review_due", {}, None)
    await run_alone(tmp_path, ["keep_design", "reopen_design"], [step], work)
    assert [e.type for e in work.emitted] == emitted


def test_the_architecture_review_comes_every_five_completed_tasks() -> None:
    assert (
        Schedule(every=5, of="developer.task.completed", append="schedule.architecture.review_due")
        in event_catalog().schedules
    )


@pytest.mark.parametrize(
    ("tool", "args", "event_type", "refusal"),
    [
        pytest.param(
            "reopen_design",
            {"reason": "Simpler."},
            "manager.task.assigned",
            NOT_TO_REOPEN,
            id="the-design-reopened-off-an-escalation-or-review",
        ),
        pytest.param(
            "keep_design",
            {"summary": "Fine."},
            "manager.task.assigned",
            NOT_ON_REVIEW,
            id="the-design-kept-off-a-review",
        ),
        pytest.param(
            "reopen_plan",
            {"reason": "Smaller tasks."},
            "developer.task.blocked",
            NOT_TO_REOPEN_PLAN,
            id="the-plan-reopened-off-an-escalation",
        ),
        pytest.param(
            "raise_escalation",
            {"to": "product-manager", "question": "Search?"},
            "any.escalation.raised",
            PASSED_ON_ONCE,
            id="a-question-passed-on-twice",
        ),
        pytest.param(
            "raise_escalation",
            {"to": "product-manager", "question": "Search?"},
            "any.escalation.answered",
            PASSED_ON_ONCE,
            id="a-question-passed-on-again-after-its-answer",
        ),
        pytest.param(
            "complete_plan",
            {},
            "any.escalation.deferred",
            RELAY_DEFERRAL,
            id="a-deferral-of-a-passed-on-question-kept",
        ),
        pytest.param(
            "raise_escalation",
            {"to": "product-manager", "question": "Search?"},
            "any.escalation.deferred",
            RELAY_DEFERRAL,
            id="a-deferral-of-a-passed-on-question-passed-on-again",
        ),
    ],
)
async def test_a_tool_off_its_event_is_refused_in_the_run(
    tmp_path: Path, tool: str, args: dict[str, Any], event_type: str, refusal: str
) -> None:
    passed_on: dict[str, JsonValue] = {"type": "any.escalation.raised", "payload": {}, "id": 1}
    work = on(event_type, {"to": "manager", "asked_on": passed_on})
    results = await run_alone(tmp_path, [tool], [ToolCallPart(tool, args)], work)
    assert work.emitted == []
    assert refusal in results


async def test_a_question_nobody_could_answer_isnt_asked_again(tmp_path: Path) -> None:
    asked_on: dict[str, JsonValue] = {"type": "manager.task.assigned", "payload": {}, "id": 1}
    reply = {"reply_to": 2, "answer": "Nobody could answer.", "asked_on": asked_on}
    work = on("any.escalation.answered", reply, emitted_by="supervisor")
    call = ToolCallPart("raise_escalation", {"to": "architect", "question": "Search?"})
    results = await run_alone(tmp_path, ["raise_escalation"], [call], work)
    assert work.emitted == []
    assert ESCALATION_ADVICE in results


async def test_after_a_deferral_the_plan_waits_with_a_task_to_do(tmp_path: Path) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    await graph.append([new("manager.task.created", "t1", **TASK)])
    asked_on: dict[str, JsonValue] = {"type": "architect.design.finalized", "payload": {}, "id": 1}
    work = on("any.escalation.deferred", {"reply_to": 2, "reason": "API.", "asked_on": asked_on})
    await run_alone(tmp_path, ["complete_plan"], [ToolCallPart("complete_plan", {})], work)
    assert [e.type for e in work.emitted] == ["manager.plan.checked"]


async def test_at_the_design_cap_an_answer_leaves_only_finalizing(tmp_path: Path) -> None:
    graph = SqliteWorkGraph(tmp_path / "events.sqlite")
    sent_back = "challenger.design.changes_requested"
    await graph.append([NewEvent(sent_back, "challenger-1", None)] * 3)
    asked_on: dict[str, JsonValue] = {"type": sent_back, "payload": {}, "id": 3}
    work = on(
        "any.escalation.answered", {"reply_to": 4, "answer": "Keep it.", "asked_on": asked_on}
    )
    submit = [ToolCallPart("submit_design", {"document": "docs/design/booking.md"})]
    (refusal, *_) = await run_alone(tmp_path, ["submit_design"], submit, work)
    assert "goes to review no more" in refusal
    assert "raise_escalation" not in refusal


def test_a_nit_is_a_suggestion_that_never_sends_work_back() -> None:
    nit = Finding(severity="nit", where="form.py", problem="Long name.", fix="Shorten it.")
    assert checked_suggestions([nit], send_back="request_task_changes") == [nit.model_dump()]
    with pytest.raises(ModelRetry):
        checked_findings([nit], approve="approve_task")


async def test_a_first_asker_may_ask_again_on_its_answer(tmp_path: Path) -> None:
    asked_on: dict[str, JsonValue] = {"type": "manager.task.assigned", "payload": {}, "id": 1}
    answer: dict[str, JsonValue] = {"reply_to": 2, "answer": "Ask QA.", "asked_on": asked_on}
    work = on("any.escalation.answered", answer)
    ask = [ToolCallPart("raise_escalation", {"to": "qa", "question": "Which browsers?"})]
    await run_alone(tmp_path, ["raise_escalation"], ask, work)
    assert [e.type for e in work.emitted] == ["any.escalation.raised"]


@pytest.mark.parametrize(
    ("asked_on", "offered"),
    [
        pytest.param(
            {"type": "manager.task.assigned", "payload": {}, "id": 1}, True, id="asked-first"
        ),
        pytest.param(
            {"type": "any.escalation.raised", "payload": {}, "id": 1}, False, id="passed-on"
        ),
    ],
)
async def test_a_run_on_an_escalation_is_offered_asking_on_only_once(
    tmp_path: Path, asked_on: dict[str, JsonValue], *, offered: bool
) -> None:
    work = on("any.escalation.raised", {"to": "manager", "asked_on": asked_on})
    plan = [ToolCallPart("complete_plan", {})]
    results = await run_alone(tmp_path, ["complete_plan"], plan, work)
    assert work.emitted == []
    assert any(ANSWER_FIRST in result for result in results)
    assert offered == any(OR_ASK_FIRST in result for result in results)
