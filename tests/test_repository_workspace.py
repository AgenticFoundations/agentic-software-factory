"""A run works on its branch's last saved commit, and what it commits is saved with the project."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from asf_contracts.agents import PublishedAgent
from asf_project_runtime.capabilities import repository_workspace
from asf_project_runtime.capabilities.catalog import project_capabilities
from asf_project_runtime.capabilities.errors import WorkOffBranchError, WorkTooLargeError
from asf_project_runtime.capabilities.project_sandbox import COMMIT_FIRST
from asf_project_runtime.engine.engine import build_agent
from asf_project_runtime.repository.errors import NotACommitError, RepositoryChangedError
from asf_project_runtime.repository.files import FileRepositoryStore
from asf_project_runtime.run_work import RunWork
from asf_project_runtime.workgraph.base import Event
from conftest import FakeSandboxRunner, replying, scripted, tool_registry
from pydantic_ai.messages import ModelMessage, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import UsageLimits
from pydantic_ai_harness.work_log import InMemoryWorkLogStore

ARCHITECT = PublishedAgent.model_validate(
    {
        "id": "6a2e9d4c-1b7f-4a3e-9c5d-8e0f2b6a4d1c",
        "agent_key": "architect",
        "name": "architect-1",
        "system_prompt": "Do what you are asked.",
        "tools": ["submit_design"],
        "capabilities": ["code_write"],
        "skills": [],
        "permission_policy": "code",
    }
)
SUBMIT = ToolCallPart("submit_design", {"document": "design.md"}, tool_call_id="d")
PM = ARCHITECT.model_copy(
    update={"tools": ("record_requirements_draft",), "capabilities": ("chat", "code_write")}
)
DRAFT = ToolCallPart(
    "record_requirements_draft", {"document": "r.sdoc", "changed_ids": []}, tool_call_id="r"
)


def on(task: str | None = None) -> RunWork:
    event = Event(
        id=7,
        type="pm.requirements.finalized",
        status="running",
        emitted_by="product-manager-1",
        handler="architect-1",
        priority=2,
        task=task,
        payload={},
        not_before=None,
        created_at=datetime.now(UTC),
    )
    return RunWork(event=event)


def shell(command: str) -> ToolCallPart:
    return ToolCallPart("shell", {"command": command}, tool_call_id=f"s-{uuid4().hex}")


def commit(name: str) -> ToolCallPart:
    return shell(f"printf {name} > {name}.md && git add -A && git commit -qm {name}")


def committed_files() -> ToolCallPart:
    return shell("git ls-files | tr '\\n' ' '")


async def tool_results(
    sandbox: Path,
    store: FileRepositoryStore,
    steps: list[ToolCallPart] | FunctionModel,
    work: RunWork,
    agent: PublishedAgent = ARCHITECT,
) -> list[str]:
    capabilities = project_capabilities(FakeSandboxRunner(sandbox), store, InMemoryWorkLogStore())
    attended = "chat" in agent.capabilities
    model = steps if isinstance(steps, FunctionModel) else scripted(steps, "Done.")
    built = build_agent(model, tool_registry(), capabilities, agent, attended=attended)
    result = await built.run("Go.", deps=work)
    return [
        str(part.content)
        for message in result.all_messages()
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]


async def test_each_commit_is_saved_and_the_next_run_works_on_it_in_any_sandbox(
    tmp_path: Path,
) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    first, second = on(), on()
    await tool_results(tmp_path / "a", store, [commit("one"), SUBMIT], first)
    await tool_results(tmp_path / "b", store, [commit("two"), SUBMIT], second)
    head = await store.head("main")
    assert [e.payload["commit"] for e in second.emitted] == [head]
    assert first.emitted[0].payload["commit"] != head

    read = ToolCallPart("read_file", {"path": "one.md"}, tool_call_id="r")
    results = await tool_results(tmp_path / "c", store, [read, committed_files()], RunWork(), PM)
    assert "one" in results[0]
    assert results[1].splitlines()[0].split() == ["one.md", "two.md"]


async def test_a_runs_working_copy_goes_with_the_run(tmp_path: Path) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    await tool_results(
        tmp_path / "sandbox", store, [commit("one"), shell("printf x > notes.md")], on()
    )
    assert list((tmp_path / "sandbox" / "runs").iterdir()) == []


async def test_runs_at_once_in_one_sandbox_each_keep_their_own_work(tmp_path: Path) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    sandbox = tmp_path / "sandbox"
    await tool_results(sandbox, store, [commit("base"), SUBMIT], on())
    await asyncio.gather(
        tool_results(sandbox, store, [commit("design"), SUBMIT], on()),
        tool_results(sandbox, store, [commit("feature"), SUBMIT], on(task="t1")),
    )
    on_main = await tool_results(sandbox, store, [committed_files(), SUBMIT], on())
    on_task = await tool_results(sandbox, store, [committed_files(), SUBMIT], on(task="t1"))
    assert on_main[0].splitlines()[0].split() == ["base.md", "design.md"]
    assert on_task[0].splitlines()[0].split() == ["base.md", "feature.md"]


async def test_of_two_runs_at_once_on_one_branch_only_the_first_to_end_is_saved(
    tmp_path: Path,
) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    sandbox = tmp_path / "sandbox"
    await tool_results(sandbox, store, [commit("base"), SUBMIT], on())
    works = [on(), on()]
    ended = await asyncio.gather(
        *(
            tool_results(sandbox, store, [commit(name), SUBMIT], work)
            for name, work in zip(["x", "y"], works, strict=True)
        ),
        return_exceptions=True,
    )
    assert sum(isinstance(e, RepositoryChangedError) for e in ended) == 1
    saved = next(w for w, e in zip(works, ended, strict=True) if not isinstance(e, BaseException))
    assert saved.emitted[0].payload["commit"] == await store.head("main")


async def test_a_task_starts_from_main_and_can_be_compared_with_it(tmp_path: Path) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    await tool_results(tmp_path / "a", store, [commit("one"), SUBMIT], on())
    main = await store.head("main")
    work = on(task="t1")
    results = await tool_results(
        tmp_path / "b",
        store,
        [commit("two"), shell("git diff --name-only origin/main...HEAD")],
        work,
    )
    assert results[1].splitlines()[0] == "two.md"
    assert await store.head("main") == main
    assert await store.head("task/t1") not in {None, main}


async def test_work_too_large_to_keep_is_not_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(repository_workspace, "MAX_BUNDLE_BYTES", 10)
    store = FileRepositoryStore(tmp_path / "repository")
    with pytest.raises(WorkTooLargeError):
        await tool_results(tmp_path / "sandbox", store, [commit("one"), SUBMIT], on())
    assert await store.head("main") is None


async def test_work_that_doesnt_build_on_its_start_is_not_saved(tmp_path: Path) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    await tool_results(tmp_path / "a", store, [commit("one"), SUBMIT], on())
    main = await store.head("main")
    elsewhere = shell("git checkout -q --orphan other && git commit -qm other")
    with pytest.raises(WorkOffBranchError):
        await tool_results(tmp_path / "b", store, [elsewhere, SUBMIT], on())
    assert await store.head("main") == main
    assert list((tmp_path / "b" / "runs").iterdir()) == []


async def test_a_run_ending_with_work_uncommitted_is_sent_back_to_commit_it(
    tmp_path: Path,
) -> None:
    def reply(messages: list[ModelMessage], _info: AgentInfo) -> str | ToolCallPart:
        made = [p for m in messages for p in m.parts if isinstance(p, ToolCallPart)]
        sent_back = any(
            COMMIT_FIRST in str(getattr(p, "content", "")) for m in messages for p in m.parts
        )
        if not made:
            return shell("printf x > notes.md")
        if sent_back and len(made) == 1:
            return shell("git add -A && git commit -qm notes")
        return "Done."

    store = FileRepositoryStore(tmp_path / "repository")
    await tool_results(tmp_path / "a", store, replying(reply), on())
    results = await tool_results(tmp_path / "b", store, [committed_files()], on())
    assert results[0].split()[:1] == ["notes.md"]


async def test_a_run_at_its_last_step_ends_with_its_commits_saved(tmp_path: Path) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    capabilities = project_capabilities(
        FakeSandboxRunner(tmp_path / "sandbox"), store, InMemoryWorkLogStore()
    )
    left_out = shell("printf a > a.md && git add -A && git commit -qm a && printf x > notes.md")
    built = build_agent(
        scripted([left_out], "Done."), tool_registry(), capabilities, ARCHITECT, attended=False
    )
    await built.run("Go.", deps=on(), usage_limits=UsageLimits(request_limit=2))
    assert await store.head("main") is not None


async def test_a_chat_turn_that_never_uses_the_sandbox_names_the_commit_it_would_start_from(
    tmp_path: Path,
) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    await tool_results(tmp_path / "a", store, [commit("one"), SUBMIT], on())
    work = RunWork()
    await tool_results(tmp_path / "b", store, [DRAFT], work, PM)
    assert work.emitted[0].payload["commit"] == await store.head("main")
    assert not (tmp_path / "b" / "repo.git").exists()


async def test_the_store_keeps_one_bundle_per_head_and_never_overwrites_one(
    tmp_path: Path,
) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    first, second = "a" * 40, "b" * 40
    await store.save("main", first, b"one", expected_head=None)
    with pytest.raises(RepositoryChangedError):
        await store.save("main", second, b"two", expected_head=None)
    await store.save("task/t1", first, b"forged", expected_head=None)
    assert await store.bundle(first) == b"one"
    await store.save("main", second, b"two", expected_head=first)
    assert await store.bundle(first) == b"one"
    await store.save("task/t1", second, b"two", expected_head=first)
    with pytest.raises(RepositoryChangedError):
        await store.bundle(first)
    assert sorted(p.name for p in (tmp_path / "repository" / "bundles").iterdir()) == [
        f"{second}.bundle"
    ]


async def test_a_commit_name_from_the_sandbox_never_names_a_file_outside_the_store(
    tmp_path: Path,
) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    with pytest.raises(NotACommitError):
        await store.save("main", "../../escaped", b"x", expected_head=None)
    assert not (tmp_path / "escaped.bundle").exists()
