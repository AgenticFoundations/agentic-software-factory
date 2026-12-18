import asyncio
from pathlib import Path

import httpx2
import pytest
from asf_project_runtime.agents import service
from asf_project_runtime.api import dependencies
from asf_project_runtime.sandboxes.errors import SandboxNotReadyError
from conftest import FakeSandboxRunner, Start, project_runtime_app
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel

ASK = "/public/ask-model"

SCRIPT = [
    ToolCallPart("write_file", {"path": "hello.py", "content": 'print("hi")\n'}, tool_call_id="w"),
    ToolCallPart("shell", {"command": "python3 hello.py"}, tool_call_id="s"),
]


def scripted() -> FunctionModel:
    def fn(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        made = [p for m in messages for p in m.parts if isinstance(p, ToolCallPart)]
        if len(made) < len(SCRIPT):
            return ModelResponse(parts=[SCRIPT[len(made)]])
        return ModelResponse(parts=[TextPart("It printed hi.")])

    return FunctionModel(fn, model_name="local-coder")


def seen_tools(names: list[str]) -> FunctionModel:
    def fn(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        names.extend(tool.name for tool in info.function_tools)
        return ModelResponse(parts=[TextPart("ok")])

    return FunctionModel(fn, model_name="local-coder")


def ask(start: Start, model: Model, root: Path, error: Exception | None = None) -> httpx2.Response:
    app = project_runtime_app(
        {
            dependencies.model: lambda: model,
            dependencies.sandbox_runner: lambda: FakeSandboxRunner(root, error),
        }
    )
    return start(app).post(ASK, json={"prompt": "Write and run hello.py."})


def test_the_agent_writes_runs_and_reports(tmp_path: Path, start: Start) -> None:
    response = ask(start, scripted(), tmp_path)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["sandbox_id"] == "sandbox-1"
    assert (tmp_path / "hello.py").read_text() == 'print("hi")\n'
    assert len(body["tool_calls"]) == 2
    assert [call["name"] for call in body["tool_calls"]] == ["write_file", "shell"]
    assert body["tool_calls"][0]["result"].startswith("Wrote")
    assert body["tool_calls"][1]["result"].splitlines()[0] == "hi"


def test_a_named_sandbox_is_handed_to_the_workspace(tmp_path: Path, start: Start) -> None:
    runner = FakeSandboxRunner(tmp_path)
    app = project_runtime_app(
        {
            dependencies.model: lambda: scripted(),
            dependencies.sandbox_runner: lambda: runner,
        }
    )
    response = start(app).post(
        ASK, json={"prompt": "Write and run hello.py.", "sandbox_id": "named-1"}
    )
    assert response.status_code == 200, response.text
    assert runner.picked == ["named-1"]


def test_a_run_past_its_budget_is_a_problem_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start: Start
) -> None:
    monkeypatch.setattr(service, "RUN_SECONDS", 0.5)

    async def waiting(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        await asyncio.sleep(30)
        return ModelResponse(parts=[TextPart("late")])

    response = ask(start, FunctionModel(waiting), tmp_path)
    assert response.status_code == 504
    assert response.json()["detail"] == "The agent ran out of time; ask for a smaller step."


def test_a_sandbox_that_is_not_ready_is_reported(tmp_path: Path, start: Start) -> None:
    response = ask(start, scripted(), tmp_path, SandboxNotReadyError())
    assert response.status_code == 409
    assert response.json()["detail"] == "The sandbox isn't ready yet."


def test_the_agent_gets_exactly_the_coding_tools_without_delegation(
    tmp_path: Path, start: Start
) -> None:
    names: list[str] = []
    response = ask(start, seen_tools(names), tmp_path)
    assert response.status_code == 200
    assert sorted(names) == [
        "edit_file",
        "grep",
        "list_files",
        "read_file",
        "shell",
        "write_file",
    ]


def test_tool_records_pair_by_id_and_cut_long_results() -> None:
    messages: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart("go")]),
        ModelResponse(parts=[ToolCallPart("shell", {"command": "ls"}, tool_call_id="s1")]),
        ModelRequest(
            parts=[
                ToolReturnPart("shell", "A" * 5000 + "END", tool_call_id="s1"),
            ]
        ),
        ModelResponse(parts=[ToolCallPart("edit_file", {"path": "a.txt"}, tool_call_id="s2")]),
        ModelRequest(
            parts=[
                ToolReturnPart("edit_file", "text not found", tool_call_id="s2", outcome="retried"),
            ]
        ),
    ]
    records = service._tool_calls(messages)
    assert len(records) == 2
    cut = records[0].result
    assert len(cut) == service.TOOL_RESULT_CHARS
    assert cut.startswith("A") and cut.endswith("END")
    # A failed call's record holds the error text the model saw.
    assert records[1].result == '{"error":"text not found"}'
