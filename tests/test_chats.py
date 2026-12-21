import asyncio
import json
from collections.abc import AsyncIterator
from functools import partial
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import httpx2
import pytest
import yaml
from ag_ui.core import RunAgentInput
from asf_contracts.agents import PublishedAgent
from asf_project_runtime.agents.service import MAX_TOKENS, AgentBuilder, build_agent
from asf_project_runtime.api import dependencies
from asf_project_runtime.capabilities.catalog import project_capabilities
from asf_project_runtime.chats import service
from asf_project_runtime.chats.adapter import ANSWER_TOO_LONG, TURN_TOO_LONG
from asf_project_runtime.sandboxes.base import SandboxRunner
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner
from asf_project_runtime.settings import SandboxServiceSettings
from asf_project_runtime.tools.catalog import project_tools
from conftest import FakeSandboxRunner, Start, project_runtime_app, replying, scripted
from fastapi import routing
from fastapi.testclient import TestClient
from opensandbox_fake import FakeOpenSandbox
from pydantic_ai.exceptions import ModelHTTPError, ModelServerError, OutputTokenLimitExceeded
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
from pydantic_ai.ui.ag_ui import AGUIAdapter
from pydantic_ai.workspaces import LocalWorkspaceBackend
from pydantic_ai_harness.ask_user import TOOL_NAME
from pydantic_ai_harness.conversation_store import SqliteConversationStore

PM = {
    "id": "5f1d2c3b-8e7a-4b6c-9d0e-1a2b3c4d5e6f",
    "agent_key": "product_manager",
    "name": "product-manager-1",
    "system_prompt": "Collect the business requirements.",
    "tools": [],
    "capabilities": ["chat"],
    "permission_policy": "read_only",
}
CODER = PM | {
    "id": "6a2e9d4c-1b7f-4a3e-9c5d-8e0f2b6a4d1c",
    "name": "coder-1",
    "capabilities": ["chat", "code_write"],
    "permission_policy": "code",
}
SILENT = PM | {"id": "7b3f0e5d-2c8a-4b4f-8d6e-9f1a3c7b5e2d", "name": "silent-1", "capabilities": []}
UPSTREAM_BODY = "upstream-body-with-the-prompt"


def chat_path(agent: dict[str, Any]) -> str:
    return f"/public/agents/{agent['id']}/chat"


def user(text: str, message_id: str = "u1") -> dict[str, str]:
    return {"id": message_id, "role": "user", "content": text}


def answer(call_id: str, content: str) -> dict[str, str]:
    return {"id": f"answer-{call_id}", "role": "tool", "toolCallId": call_id, "content": content}


def turn(*messages: dict[str, str], thread: str = "t1", **fields: object) -> dict[str, object]:
    return {"threadId": thread, "runId": "r1", "messages": list(messages), **fields}


def events(response: httpx2.Response) -> list[dict[str, Any]]:
    assert response.status_code == 200, response.text
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def types(response: httpx2.Response) -> list[str]:
    return [event["type"] for event in events(response)]


def prompts(messages: list[ModelMessage]) -> list[str]:
    return [
        str(part.content)
        for message in messages
        for part in message.parts
        if isinstance(part, UserPromptPart)
    ]


@pytest.fixture(autouse=True)
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    agents = tmp_path / "agents.yaml"
    agents.write_text(yaml.safe_dump([PM, CODER, SILENT]))
    monkeypatch.setenv("ASF_AGENTS_PATH", str(agents))


def runtime(start: Start, model: Model, runner: SandboxRunner | None = None) -> TestClient:
    runner = runner or FakeSandboxRunner(Path("unused"))
    return start(
        project_runtime_app(
            {
                dependencies.model: lambda: model,
                dependencies.tool_registry: lambda: project_tools(),
                dependencies.capability_registry: lambda: project_capabilities(runner),
            }
        )
    )


def test_a_turn_streams_the_reply_as_ag_ui_events(start: Start) -> None:
    seen: dict[str, object] = {}

    def reply(_messages: list[ModelMessage], info: AgentInfo) -> str:
        seen["instructions"] = info.instructions
        seen["max_tokens"] = (info.model_settings or {}).get("max_tokens")
        return "Hello."

    response = runtime(start, replying(reply)).post(chat_path(PM), json=turn(user("Hi")))
    assert response.headers["content-type"].startswith("text/event-stream")
    assert types(response) == [
        "RUN_STARTED",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "CUSTOM",
        "RUN_FINISHED",
    ]
    assert PM["system_prompt"] in str(seen["instructions"])
    assert seen["max_tokens"] == MAX_TOKENS


def test_the_second_turn_sees_the_first_from_the_store(start: Start) -> None:
    seen: list[list[str]] = []

    def reply(messages: list[ModelMessage], _info: AgentInfo) -> str:
        seen.append(prompts(messages))
        return f"Reply {len(seen)}."

    client = runtime(start, replying(reply))
    events(client.post(chat_path(PM), json=turn(user("First"))))
    events(client.post(chat_path(PM), json=turn(user("Second", "u2"))))
    assert seen == [["First"], ["First", "Second"]]
    [snapshot] = [
        e for e in events(client.get(f"{chat_path(PM)}/t1")) if e["type"] == "MESSAGES_SNAPSHOT"
    ]
    assert [(m["role"], m.get("content")) for m in snapshot["messages"]] == [
        ("user", "First"),
        ("assistant", "Reply 1."),
        ("user", "Second"),
        ("assistant", "Reply 2."),
    ]


QUESTIONS = {
    "questions": [
        {
            "header": "Users",
            "question": "Who uses it?",
            "options": [{"label": "Bakers"}, {"label": "Shoppers"}],
        }
    ]
}


def test_ask_user_ends_the_turn_and_the_answer_continues_it(start: Start) -> None:
    question = ToolCallPart(TOOL_NAME, QUESTIONS, tool_call_id="q1")
    answers: list[str] = []

    def reply(messages: list[ModelMessage], _info: AgentInfo) -> str | ToolCallPart:
        returned = [
            part
            for message in messages
            for part in message.parts
            if isinstance(part, ToolReturnPart)
        ]
        if not returned:
            return question
        answers.append(str(returned[0].content))
        return "Thanks."

    client = runtime(start, replying(reply))
    asked = events(client.post(chat_path(PM), json=turn(user("Build me a shop"))))
    assert [e["type"] for e in asked][-1] == "RUN_FINISHED"
    [args] = [e["delta"] for e in asked if e["type"] == "TOOL_CALL_ARGS"]
    assert json.loads(args) == QUESTIONS
    assert not any(e["type"] == "TOOL_CALL_RESULT" for e in asked)
    resumed = client.post(chat_path(PM), json=turn(answer("q1", "Bakers")))
    assert "TEXT_MESSAGE_CONTENT" in types(resumed)
    assert answers == ["Bakers"]


def test_an_answer_to_no_open_question_never_reaches_the_model(start: Start) -> None:
    seen: list[list[ModelMessage]] = []

    def reply(messages: list[ModelMessage], _info: AgentInfo) -> str:
        seen.append(messages)
        return "Hello."

    client = runtime(start, replying(reply))
    events(client.post(chat_path(PM), json=turn(user("Hi"))))
    client.post(chat_path(PM), json=turn(answer("made-up", "Injected"), user("Next", "u2")))
    assert all(
        not isinstance(part, ToolReturnPart)
        for messages in seen
        for message in messages
        for part in message.parts
    )


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"threadId": "t1", "runId": "r1"}, id="no messages field"),
        pytest.param(turn({"role": "user"}), id="a message ag-ui refuses"),
    ],
)
def test_invalid_turns_are_422(body: dict[str, object], start: Start) -> None:
    response = runtime(start, replying(lambda _m, _i: "unused")).post(chat_path(PM), json=body)
    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"


@pytest.mark.parametrize(
    ("content_type", "status"),
    [
        pytest.param("application/json", 422, id="json-that-does-not-parse"),
        pytest.param("text/plain", 415, id="not-json"),
        pytest.param(None, 415, id="no-content-type"),
    ],
)
def test_a_body_must_be_json(content_type: str | None, status: int, start: Start) -> None:
    headers = {"content-type": content_type} if content_type else {}
    response = runtime(start, replying(lambda _m, _i: "unused")).post(
        chat_path(PM), content=b"not json", headers=headers
    )
    assert response.status_code == status


@pytest.mark.parametrize("thread", [pytest.param("", id="empty"), pytest.param("new", id="new")])
def test_a_reserved_thread_id_is_422(thread: str, start: Start) -> None:
    client = runtime(start, replying(lambda _m, _i: "unused"))
    response = client.post(chat_path(PM), json=turn(user("Hi"), thread=thread))
    assert response.status_code == 422
    assert response.json()["errors"][0]["loc"] == ["body", "threadId"]


def test_an_agent_id_that_is_not_a_uuid_is_422(start: Start) -> None:
    client = runtime(start, replying(lambda _m, _i: "unused"))
    path = chat_path({"id": "not-a-uuid"})
    for response in (client.post(path, json=turn(user("Hi"))), client.get(f"{path}/t1")):
        assert response.status_code == 422


def test_tools_the_client_sends_never_reach_the_model(start: Start) -> None:
    seen: list[str] = []

    def reply(_messages: list[ModelMessage], info: AgentInfo) -> str:
        seen.extend(tool.name for tool in info.function_tools)
        return "Hello."

    sent = {"name": "delete_everything", "description": "Deletes.", "parameters": {}}
    events(runtime(start, replying(reply)).post(chat_path(PM), json=turn(user("Hi"), tools=[sent])))
    assert seen == ["ask_user_question"]


def test_fields_from_a_newer_ag_ui_client_are_accepted(start: Start) -> None:
    body = turn(user("Hi"), someFieldFromLater="x")
    response = runtime(start, replying(lambda _m, _i: "Hello.")).post(chat_path(PM), json=body)
    assert types(response)[-1] == "RUN_FINISHED"


@pytest.mark.parametrize(
    ("agent", "status", "detail"),
    [
        pytest.param(
            SILENT,
            409,
            "This agent doesn't chat; only agents with the chat capability do.",
            id="no chat capability",
        ),
        pytest.param(
            PM | {"id": "00000000-0000-4000-8000-000000000000"},
            404,
            "The project has no agent with this id.",
            id="unknown agent",
        ),
    ],
)
def test_only_the_projects_chat_agents_chat(
    agent: dict[str, Any], status: int, detail: str, start: Start
) -> None:
    client = runtime(start, replying(lambda _m, _i: "unused"))
    for response in (
        client.post(chat_path(agent), json=turn(user("Hi"))),
        client.get(f"{chat_path(agent)}/t1"),
    ):
        assert (response.status_code, response.json()["detail"]) == (status, detail)


def test_another_agents_or_an_unknown_thread_is_not_found(tmp_path: Path, start: Start) -> None:
    other = PM | {"id": "8c4a1f6e-3d9b-4c5a-9e7f-0a2b4d8c6f3e", "name": "pm-2"}
    (tmp_path / "agents.yaml").write_text(yaml.safe_dump([PM, other]))
    client = runtime(start, replying(lambda _m, _i: "Hello."))
    events(client.post(chat_path(PM), json=turn(user("Hi"))))
    for response in (
        client.post(chat_path(other), json=turn(user("Hi"))),
        client.get(f"{chat_path(other)}/t1"),
        client.get(f"{chat_path(PM)}/never-started"),
    ):
        assert (response.status_code, response.json()["detail"]) == (
            404,
            "The agent has no conversation with this thread id.",
        )


def test_loading_a_chat_after_a_restart_never_runs_the_agent(start: Start) -> None:
    def reply(_messages: list[ModelMessage], _info: AgentInfo) -> str:
        raise AssertionError

    events(
        runtime(start, replying(lambda _m, _i: "Hello.")).post(chat_path(PM), json=turn(user("Hi")))
    )
    restarted = runtime(start, replying(reply))
    started, snapshot, finished = events(restarted.get(f"{chat_path(PM)}/t1"))
    assert (started["type"], started["threadId"]) == ("RUN_STARTED", "t1")
    assert (snapshot["type"], len(snapshot["messages"])) == ("MESSAGES_SNAPSHOT", 2)
    assert (finished["type"], finished["runId"]) == ("RUN_FINISHED", started["runId"])


def raising(status: int, *, temporary: bool) -> FunctionModel:
    def reply(_messages: list[ModelMessage], _info: AgentInfo) -> str:
        category = ModelServerError if temporary else None
        raise ModelHTTPError.for_category(
            category, status_code=status, model_name="m", body=UPSTREAM_BODY
        )

    return replying(reply)


@pytest.mark.parametrize(
    ("model", "detail"),
    [
        pytest.param(
            raising(503, temporary=True),
            "The model is unreachable, overloaded or rate-limited. Try again later.",
            id="temporary",
        ),
        pytest.param(
            raising(401, temporary=False),
            "The gateway rejected the request: bad key, unknown model alias or prompt too long.",
            id="refused",
        ),
        pytest.param(
            replying(lambda _m, _i: (_ for _ in ()).throw(OutputTokenLimitExceeded("cut off"))),
            ANSWER_TOO_LONG,
            id="past max tokens",
        ),
        pytest.param(
            replying(lambda _m, _i: (_ for _ in ()).throw(ValueError(UPSTREAM_BODY))),
            "The agent failed during this turn; send the message again.",
            id="anything else",
        ),
    ],
)
def test_failures_end_the_turn_without_the_gateway_body(
    model: Model, detail: str, start: Start
) -> None:
    response = runtime(start, model).post(chat_path(PM), json=turn(user("Hi")))
    error = events(response)[-1]
    assert (error["type"], error["message"]) == ("RUN_ERROR", detail)
    assert UPSTREAM_BODY not in response.text


def test_a_turn_out_of_time_ends_with_an_error(
    monkeypatch: pytest.MonkeyPatch, start: Start
) -> None:
    monkeypatch.setattr(service, "TURN_SECONDS", 0.2)

    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        await asyncio.sleep(5)
        yield "late"

    model = FunctionModel(stream_function=stream, model_name="local-coder")
    error = events(runtime(start, model).post(chat_path(PM), json=turn(user("Hi"))))[-1]
    assert (error["type"], error["message"]) == (
        "RUN_ERROR",
        TURN_TOO_LONG,
    )


def test_each_turn_gets_its_own_step_budget(monkeypatch: pytest.MonkeyPatch, start: Start) -> None:
    monkeypatch.setattr(service, "TURN_REQUESTS", 1)
    client = runtime(start, replying(lambda _m, _i: "Hello."))
    for number in range(3):
        assert types(client.post(chat_path(PM), json=turn(user("Hi", f"u{number}"))))[-1] == (
            "RUN_FINISHED"
        )
    looping = runtime(start, scripted([ToolCallPart(TOOL_NAME, {}, tool_call_id="bad")], "Late."))
    error = events(looping.post(chat_path(PM), json=turn(user("Again", "u9"))))[-1]
    assert (error["type"], error["message"]) == ("RUN_ERROR", TURN_TOO_LONG)


def test_a_keep_alive_comes_while_the_agent_is_silent(
    monkeypatch: pytest.MonkeyPatch, start: Start
) -> None:
    monkeypatch.setattr(routing, "_PING_INTERVAL", 0.05)

    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        await asyncio.sleep(0.3)
        yield "Done."

    response = runtime(start, FunctionModel(stream_function=stream)).post(
        chat_path(PM), json=turn(user("Hi"))
    )
    assert ": ping" in response.text
    assert types(response)[-1] == "RUN_FINISHED"


def test_coding_tools_work_in_the_sandbox_closed_with_the_turn(
    tmp_path: Path, start: Start
) -> None:
    runner = FakeSandboxRunner(tmp_path / "sandbox")
    steps = [
        ToolCallPart(
            "write_file", {"path": "hello.py", "content": 'print("hi")\n'}, tool_call_id="w"
        ),
        ToolCallPart("shell", {"command": "python3 hello.py"}, tool_call_id="s"),
    ]
    response = runtime(start, scripted(steps, "It printed hi."), runner).post(
        chat_path(CODER), json=turn(user("Go"))
    )
    results = [e["content"] for e in events(response) if e["type"] == "TOOL_CALL_RESULT"]
    assert (tmp_path / "sandbox" / "hello.py").read_text() == 'print("hi")\n'
    assert results[1].splitlines()[0] == "hi"
    assert set(runner.asked) == {None}
    assert len(runner.closed) == len(runner.asked)


def test_the_next_turn_continues_in_the_conversations_sandbox(tmp_path: Path, start: Start) -> None:
    runner = FakeSandboxRunner(tmp_path / "sandbox")
    steps = [ToolCallPart("shell", {"command": "true"}, tool_call_id="s")]
    client = runtime(start, scripted(steps, "Done."), runner)
    events(client.post(chat_path(CODER), json=turn(user("Go"))))
    first = len(runner.asked)
    events(client.post(chat_path(CODER), json=turn(user("Again", "u2"))))
    assert set(runner.asked[first:]) == {LocalWorkspaceBackend(runner.root).ref}


def sandbox_service(api: FakeOpenSandbox) -> OpenSandboxRunner:
    settings = SandboxServiceSettings.model_validate(
        {"api_url": "http://sandbox-api.test", "api_key": "key", "ASF_PROJECT_ID": str(uuid4())}
    )
    return OpenSandboxRunner(settings, httpx.MockTransport(api.handle))


def test_a_failed_turn_still_closes_its_sandbox(tmp_path: Path, start: Start) -> None:
    runner = FakeSandboxRunner(tmp_path / "sandbox")

    def reply(messages: list[ModelMessage], _info: AgentInfo) -> ToolCallPart:
        if any(isinstance(part, ToolReturnPart) for m in messages for part in m.parts):
            raise ValueError(UPSTREAM_BODY)
        return ToolCallPart("shell", {"command": "true"}, tool_call_id="s")

    response = runtime(start, replying(reply), runner).post(chat_path(CODER), json=turn(user("Go")))
    assert types(response)[-1] == "RUN_ERROR"
    assert runner.asked
    assert len(runner.closed) == len(runner.asked)


def test_a_turn_that_uses_no_sandbox_never_asks_the_sandbox_service(start: Start) -> None:
    api = FakeOpenSandbox()
    response = runtime(start, replying(lambda _m, _i: "Hi."), sandbox_service(api)).post(
        chat_path(CODER), json=turn(user("Hi"))
    )
    assert types(response)[-1] == "RUN_FINISHED"
    assert api.requests == []


def test_a_missing_sandbox_fails_only_the_tool_call(start: Start) -> None:
    model = scripted([ToolCallPart("shell", {"command": "ls"}, tool_call_id="s")], "No files.")
    response = runtime(start, model, sandbox_service(FakeOpenSandbox())).post(
        chat_path(CODER), json=turn(user("Go"))
    )
    results = [e["content"] for e in events(response) if e["type"] == "TOOL_CALL_RESULT"]
    assert results == ["The project has no sandboxes ready yet."]
    assert types(response)[-1] == "RUN_FINISHED"


def builder(model: Model) -> AgentBuilder:
    return partial(
        build_agent, model, project_tools(), project_capabilities(FakeSandboxRunner(Path("unused")))
    )


def pm() -> PublishedAgent:
    return PublishedAgent.model_validate(PM)


def run_input(*messages: dict[str, str]) -> RunAgentInput:
    return AGUIAdapter.build_run_input(json.dumps(turn(*messages)).encode())


async def test_a_turn_cut_off_midway_is_not_saved(tmp_path: Path) -> None:
    store = SqliteConversationStore(database=tmp_path / "chat.sqlite")
    stopped: list[bool] = []

    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        try:
            yield "Thinking"
            await asyncio.sleep(30)
            yield "never"
        finally:
            stopped.append(True)

    turn_events = service.chat(
        builder(FunctionModel(stream_function=stream)),
        pm(),
        run_input(user("Hi")),
        store=store,
    )
    async for event in turn_events:
        if event.type == "TEXT_MESSAGE_CONTENT":
            break
    await turn_events.aclose()
    assert stopped == [True]
    assert await store.load("t1", scope=PM["id"]) is None


async def test_two_turns_at_once_save_only_one(tmp_path: Path) -> None:
    store = SqliteConversationStore(database=tmp_path / "chat.sqlite")
    both = asyncio.Barrier(2)

    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        await both.wait()
        yield "Hello."

    async def one(text: str) -> list[Any]:
        return [
            event
            async for event in service.chat(
                builder(FunctionModel(stream_function=stream)),
                pm(),
                run_input(user(text)),
                store=store,
            )
        ]

    async with asyncio.timeout(5):
        first, second = await asyncio.gather(one("A"), one("B"))
    ends = sorted(events[-1].type for events in (first, second))
    assert ends == ["RUN_ERROR", "RUN_FINISHED"]
    conversation = await store.load("t1", scope=PM["id"])
    assert conversation is not None
    assert len(conversation.messages) == 2
    assert isinstance(conversation.messages[0], ModelRequest)
    assert isinstance(conversation.messages[1], ModelResponse)
    assert isinstance(conversation.messages[1].parts[0], TextPart)
