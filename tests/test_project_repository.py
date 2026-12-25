"""A run works on its branch's last saved commit, and what it commits is saved with the project."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from asf_contracts.agents import PublishedAgent
from asf_project_runtime.capabilities.catalog import project_capabilities
from asf_project_runtime.engine.engine import build_agent
from asf_project_runtime.repository.errors import RepositoryChangedError
from asf_project_runtime.repository.files import FileRepositoryStore
from asf_project_runtime.run_work import RunWork
from asf_project_runtime.workgraph.base import Event
from conftest import FakeSandboxRunner, scripted, tool_registry
from pydantic_ai.messages import ToolCallPart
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
    return ToolCallPart("shell", {"command": command}, tool_call_id="s")


def commit(text: str) -> ToolCallPart:
    return shell(f"printf {text} > design.md && git add -A && git commit -qm {text}")


async def run(
    sandbox: Path,
    store: FileRepositoryStore,
    steps: list[ToolCallPart],
    work: RunWork,
    agent: PublishedAgent = ARCHITECT,
) -> RunWork:
    capabilities = project_capabilities(FakeSandboxRunner(sandbox), store, InMemoryWorkLogStore())
    attended = "chat" in agent.capabilities
    built = build_agent(
        scripted(steps, "Done."), tool_registry(), capabilities, agent, attended=attended
    )
    await built.run("Go.", deps=work)
    return work


def ref(sandbox: Path, name: str) -> str:
    return (sandbox / ".git" / name).read_text().strip()


async def test_a_commit_is_saved_and_the_next_run_works_on_it_in_any_sandbox(
    tmp_path: Path,
) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    first = await run(tmp_path / "a", store, [commit("one"), SUBMIT], on())
    saved = await store.head("main")
    assert saved == ref(tmp_path / "a", "refs/heads/main")
    assert [e.payload["commit"] for e in first.emitted] == [saved]

    await run(tmp_path / "b", store, [shell("true"), SUBMIT], on())
    assert (tmp_path / "b" / "design.md").read_text() == "one"


async def test_what_a_run_left_uncommitted_is_gone_from_the_next(tmp_path: Path) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    sandbox = tmp_path / "sandbox"
    await run(sandbox, store, [commit("one"), shell("printf draft > notes.md"), SUBMIT], on())
    await run(sandbox, store, [shell("true"), SUBMIT], on())
    assert not (sandbox / "notes.md").exists()


async def test_a_task_works_on_its_own_branch_from_main(tmp_path: Path) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    await run(tmp_path / "a", store, [commit("one"), SUBMIT], on())
    main = await store.head("main")
    work = await run(tmp_path / "b", store, [commit("two"), SUBMIT], on(task="t1"))
    sandbox = tmp_path / "b"
    assert ref(sandbox, "HEAD") == "ref: refs/heads/task/t1"
    assert ref(sandbox, "refs/heads/main") == main
    assert await store.head("main") == main
    assert await store.head("task/t1") == work.emitted[0].payload["commit"]


async def test_a_chat_turn_that_never_uses_the_sandbox_names_the_commit_it_would_start_from(
    tmp_path: Path,
) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    await run(tmp_path / "a", store, [commit("one"), SUBMIT], on())
    work = await run(tmp_path / "b", store, [DRAFT], RunWork(), PM)
    assert work.emitted[0].payload["commit"] == await store.head("main")
    assert not (tmp_path / "b" / ".git").exists()


async def test_a_branch_another_run_moved_meanwhile_is_not_overwritten(tmp_path: Path) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    await store.save("main", "a" * 40, b"one", parent=None)
    with pytest.raises(RepositoryChangedError):
        await store.save("main", "b" * 40, b"two", parent=None)
    assert await store.head("main") == "a" * 40


async def test_a_commit_name_from_the_sandbox_never_names_a_file_outside_the_store(
    tmp_path: Path,
) -> None:
    store = FileRepositoryStore(tmp_path / "repository")
    with pytest.raises(ValueError, match="Not a commit id"):
        await store.save("main", "../../escaped", b"x", parent=None)
    assert not (tmp_path / "escaped.bundle").exists()
