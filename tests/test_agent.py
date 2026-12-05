"""Agent, sandbox client and CLI output, with a fake model and a fake sandbox transport."""

import json
from collections.abc import Callable
from typing import Any

import pytest
from asf_agent_harness.agent import build_agent, tool_schema
from asf_agent_harness.cli import print_step
from asf_sandbox_client import SandboxClient, SandboxError
from asf_tool_registry import (
    ListFilesRequest,
    ReadFileRequest,
    RunCommandRequest,
    RunCommandResult,
    WriteFileResult,
)
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel


def fake_helper(
    replies: dict[str, dict[str, Any]], seen: list[dict[str, Any]]
) -> Callable[[str], str]:
    """Transport that answers by request `op`, recording what was sent."""

    def transport(line: str) -> str:
        request = json.loads(line)
        seen.append(request)
        return json.dumps(replies[request["op"]])

    return transport


RUN_OK = {
    "result": {
        "exit_code": 0,
        "timed_out": False,
        "stdout": "5 passed",
        "stderr": "",
        "truncated": False,
        "duration_seconds": 0.5,
    }
}


# --- sandbox client ---------------------------------------------------------------------


def test_client_returns_typed_result() -> None:
    seen: list[dict[str, Any]] = []
    client = SandboxClient(fake_helper({"run": RUN_OK}, seen))
    result = client.execute(RunCommandRequest(command="pytest -q"))
    assert isinstance(result, RunCommandResult)
    assert result.stdout == "5 passed"
    assert seen[0]["op"] == "run" and seen[0]["command"] == "pytest -q"


def test_client_raises_helper_errors() -> None:
    reply = {"error": {"code": "not_found", "message": "missing.py"}}
    client = SandboxClient(fake_helper({"read": reply}, []))
    with pytest.raises(SandboxError) as exc:
        client.execute(ReadFileRequest(path="missing.py"))
    assert (exc.value.code, exc.value.message) == ("not_found", "missing.py")


def test_client_rejects_garbage_replies() -> None:
    client = SandboxClient(lambda _line: "Traceback (most recent call last): ...")
    with pytest.raises(SandboxError) as exc:
        client.execute(ListFilesRequest())
    assert exc.value.code == "bad_reply"


# --- agent ------------------------------------------------------------------------------


def test_tool_schema_hides_op_and_keeps_descriptions() -> None:
    schema = tool_schema(RunCommandRequest)
    assert "op" not in schema["properties"]
    assert schema["required"] == ["command"]
    assert schema["properties"]["command"]["description"]


def scripted_model(*steps: list[Any]) -> FunctionModel:
    """A model that returns the given parts in order, one response per request."""
    remaining = list(steps)

    def respond(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=remaining.pop(0))

    return FunctionModel(respond)


def tool_returns(messages: list[ModelMessage]) -> list[Any]:
    return [
        part.content
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]


def test_agent_runs_tools_in_sandbox_and_answers() -> None:
    seen: list[dict[str, Any]] = []
    sandbox = SandboxClient(
        fake_helper(
            {"run": RUN_OK, "write": {"result": {"path": "a.py", "bytes_written": 3}}}, seen
        )
    )
    observed: list[tuple[str, Any]] = []
    model = scripted_model(
        [ToolCallPart("write_file", {"path": "a.py", "content": "x=1"})],
        [ToolCallPart("run_command", {"command": "pytest -q"})],
        [TextPart("Done: 5 passed")],
    )
    agent = build_agent(
        model, sandbox, observe=lambda name, _req, out: observed.append((name, out))
    )

    result = agent.run_sync("fix it")

    assert result.output == "Done: 5 passed"
    assert [request["op"] for request in seen] == ["write", "run"]
    assert [name for name, _ in observed] == ["write_file", "run_command"]
    assert isinstance(observed[0][1], WriteFileResult)


def test_sandbox_errors_go_back_to_the_model_as_data() -> None:
    reply = {"error": {"code": "outside_workspace", "message": "../x"}}
    sandbox = SandboxClient(fake_helper({"read": reply}, []))
    model = scripted_model(
        [ToolCallPart("read_file", {"path": "../x"})],
        [TextPart("Can't read outside the workspace.")],
    )
    result = build_agent(model, sandbox).run_sync("read ../x")
    assert tool_returns(result.all_messages()) == [
        {"error": "outside_workspace", "message": "../x"}
    ]


def test_invalid_arguments_ask_the_model_to_retry() -> None:
    seen: list[dict[str, Any]] = []
    sandbox = SandboxClient(fake_helper({"run": RUN_OK}, seen))
    model = scripted_model(
        [ToolCallPart("run_command", {"command": ""})],  # min_length=1
        [ToolCallPart("run_command", {"command": "ls"})],
        [TextPart("ok")],
    )
    result = build_agent(model, sandbox).run_sync("list")
    first_reply = tool_returns(result.all_messages())[0]
    assert "Invalid arguments for run_command" in str(first_reply)
    assert [request["command"] for request in seen] == ["ls"]


# --- CLI output -------------------------------------------------------------------------


def test_print_step_shows_command_output_and_errors(capsys: pytest.CaptureFixture[str]) -> None:
    result = RunCommandResult.model_validate(RUN_OK["result"])
    print_step("run_command", RunCommandRequest(command="pytest -q"), result)
    print_step("read_file", ReadFileRequest(path="x"), SandboxError("not_found", "x"))
    print_step("list_files", ListFilesRequest(), WriteFileResult(path="a", bytes_written=1))
    out = capsys.readouterr().out
    assert "→ run_command {'command': 'pytest -q'}" in out
    assert "exit 0" in out and "5 passed" in out
    assert "✗ not_found: x" in out
    assert "bytes_written" in out
