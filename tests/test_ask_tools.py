import asyncio
from pathlib import Path

import httpx2
import pytest
import yaml
from asf_contracts.tools import TOOL_NAMES
from asf_project_runtime.agents import service
from asf_project_runtime.agents.errors import AgentRunTooLongError
from asf_project_runtime.api import dependencies
from asf_project_runtime.sandboxes.errors import SandboxNotReadyError
from conftest import FakeSandboxRunner, Start, project_runtime_app, scripted
from pydantic_ai.exceptions import RunTimedOut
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
AGENT = {
    "id": "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f",
    "agent_key": "developer",
    "name": "developer-1",
    "system_prompt": "Implement one issue.",
    "tools": [],
    "capabilities": [],
    "permission_policy": "code",
}

SCRIPT = [
    ToolCallPart("write_file", {"path": "hello.py", "content": 'print("hi")\n'}, tool_call_id="w"),
    ToolCallPart("shell", {"command": "python3 hello.py"}, tool_call_id="s"),
]


def hello() -> FunctionModel:
    return scripted(SCRIPT, "It printed hi.")


def seen_tools(names: list[str]) -> FunctionModel:
    def fn(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        names.extend(tool.name for tool in info.function_tools)
        return ModelResponse(parts=[TextPart("ok")])

    return FunctionModel(fn, model_name="local-coder")


async def waiting(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
    await asyncio.sleep(30)
    return ModelResponse(parts=[TextPart("late")])


def ask(start: Start, model: Model, runner: FakeSandboxRunner, **body: object) -> httpx2.Response:
    app = project_runtime_app(
        {dependencies.model: lambda: model, dependencies.sandbox_runner: lambda: runner}
    )
    return start(app).post(ASK, json={"prompt": "Write and run hello.py.", **body})


def test_the_agent_writes_runs_and_reports(tmp_path: Path, start: Start) -> None:
    runner = FakeSandboxRunner(tmp_path)
    response = ask(start, hello(), runner)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["sandbox_id"] == "sandbox-1"
    assert (tmp_path / "hello.py").read_text() == 'print("hi")\n'
    assert [call["name"] for call in body["tool_calls"]] == ["write_file", "shell"]
    assert body["tool_calls"][0]["result"].startswith("Wrote")
    assert body["tool_calls"][1]["result"].splitlines()[0] == "hi"
    assert runner.closed == [True]


def test_a_named_sandbox_is_handed_to_the_workspace(tmp_path: Path, start: Start) -> None:
    runner = FakeSandboxRunner(tmp_path)
    response = ask(start, hello(), runner, sandbox_id="named-1")
    assert response.status_code == 200, response.text
    assert runner.picked == ["named-1"]


async def test_the_run_ends_itself_before_the_outer_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "RUN_SECONDS", 30)
    monkeypatch.setattr(service, "RUN_MARGIN_SECONDS", 29.5)
    runner = FakeSandboxRunner(tmp_path)
    with pytest.raises(AgentRunTooLongError) as raised:
        await service.ask(
            FunctionModel(waiting),
            service.AskTask(prompt="Wait.", max_tokens=1024),
            runner=runner,
            agents_path=None,
        )
    assert isinstance(raised.value.__cause__, RunTimedOut)
    assert runner.closed == [True]


def test_a_run_out_of_time_is_a_problem_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start: Start
) -> None:
    monkeypatch.setattr(service, "RUN_SECONDS", 1)
    monkeypatch.setattr(service, "RUN_MARGIN_SECONDS", 0.5)
    response = ask(start, FunctionModel(waiting), FakeSandboxRunner(tmp_path))
    assert response.status_code == 504
    assert response.json()["detail"] == (
        "The agent ran out of time or steps; ask for a smaller step."
    )


def test_a_sandbox_that_is_not_ready_is_reported(tmp_path: Path, start: Start) -> None:
    response = ask(start, hello(), FakeSandboxRunner(tmp_path, SandboxNotReadyError()))
    assert response.status_code == 409
    assert response.json()["detail"] == "The sandbox isn't ready yet."


def test_without_an_agent_the_run_gets_every_coding_tool(tmp_path: Path, start: Start) -> None:
    names: list[str] = []
    response = ask(start, seen_tools(names), FakeSandboxRunner(tmp_path))
    assert response.status_code == 200
    assert sorted(names) == sorted(TOOL_NAMES)


@pytest.mark.parametrize(
    "tools",
    [
        pytest.param(["read_file", "grep"], id="only the agent's tools"),
        pytest.param([], id="an agent without tools gets none"),
    ],
)
def test_a_named_agent_gets_only_its_own_tools(
    tools: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start: Start
) -> None:
    agents = tmp_path / "agents.yaml"
    agents.write_text(yaml.safe_dump([AGENT | {"tools": tools}]))
    monkeypatch.setenv("ASF_AGENTS_PATH", str(agents))
    names: list[str] = []
    response = ask(start, seen_tools(names), FakeSandboxRunner(tmp_path), agent_id=AGENT["id"])
    assert response.status_code == 200, response.text
    assert sorted(names) == sorted(tools)


@pytest.mark.parametrize(
    ("returned", "expected"),
    [
        pytest.param(
            ToolReturnPart("shell", "A" * 2000, tool_call_id="c"),
            "A" * 2000,
            id="a result at the limit is kept whole",
        ),
        pytest.param(
            ToolReturnPart("shell", "A" * 2001, tool_call_id="c"),
            "A" * 993 + service.CUT_MARKER + "A" * 994,
            id="a longer result keeps both ends around the marker",
        ),
        pytest.param(
            ToolReturnPart("edit_file", "text not found", tool_call_id="c", outcome="retried"),
            '{"error":"text not found"}',
            id="a failed call holds the error the model saw",
        ),
    ],
)
def test_tool_records_pair_each_call_with_its_result(
    returned: ToolReturnPart, expected: str
) -> None:
    messages: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart("go")]),
        ModelResponse(parts=[ToolCallPart(returned.tool_name, {"x": 1}, tool_call_id="c")]),
        ModelRequest(parts=[returned]),
    ]
    [record] = service._tool_calls(messages)
    assert (record.name, record.args, record.result) == (returned.tool_name, '{"x":1}', expected)
