from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from asf_control_plane import dependencies
from asf_control_plane.common import ProjectState
from asf_control_plane.db import create_db_engine
from asf_control_plane.main import create_app, run_reconciler
from asf_control_plane.projects.entities import ProjectRecord
from asf_project_runtime.api import dependencies as runtime_dependencies
from asf_project_runtime.capabilities.capability_registry import CapabilityRegistry
from asf_project_runtime.capabilities.catalog import project_capabilities
from asf_project_runtime.main import create_app as create_runtime_app
from asf_project_runtime.repository.files import FileRepositoryStore
from asf_project_runtime.sandboxes.base import SandboxRunner
from asf_project_runtime.tools.catalog import project_tools
from asf_project_runtime.tools.tool_registry import ToolRegistry
from asf_project_runtime.workgraph.sqlite import SqliteWorkGraph
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from pydantic_ai.workspaces import LocalWorkspaceBackend, WorkspaceRef
from pydantic_ai_harness.work_log import InMemoryWorkLogStore
from sqlalchemy import Engine, text, update
from sqlalchemy.orm import Session
from testcontainers.community.postgres import PostgresContainer

ALEMBIC_INI = "apps/control_plane/alembic.ini"
LOCAL = "http://localhost"
PROJECTS = "/api/v1/projects"
DEMO = {"slug": "demo", "name": "Demo"}

Overrides = Mapping[Callable[..., Any], Callable[..., Any]]
Start = Callable[[FastAPI], TestClient]


def unused() -> None:
    pass


@pytest.fixture(autouse=True)
def runtime_data_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASF_DATA_PATH", str(tmp_path))


def control_plane_app(overrides: Overrides | None = None) -> FastAPI:
    app = create_app()
    app.dependency_overrides = {
        run_reconciler: unused,
        dependencies.engine: unused,
        dependencies.resources: unused,
        dependencies.sandbox_service: unused,
        dependencies.role_models: unused,
        **(overrides or {}),
    }
    return app


def project_runtime_app(overrides: Overrides | None = None) -> FastAPI:
    app = create_runtime_app()
    app.dependency_overrides = {runtime_dependencies.model: unused, **(overrides or {})}
    return app


@pytest.fixture
def start() -> Iterator[Start]:
    with ExitStack() as stack:
        yield lambda app: stack.enter_context(TestClient(app, base_url=LOCAL))


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    with PostgresContainer("postgres:17-alpine", driver="psycopg") as postgres:
        yield postgres.get_connection_url()


@pytest.fixture
def alembic_config(database_url: str) -> Config:
    config = Config(ALEMBIC_INI)
    config.set_main_option("sqlalchemy.url", database_url)
    return config


@pytest.fixture
def engine(alembic_config: Config, database_url: str) -> Iterator[Engine]:
    command.upgrade(alembic_config, "head")
    engine = create_db_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE projects CASCADE"))
    yield engine
    engine.dispose()


@pytest.fixture
def overrides() -> Overrides:
    return {}


@pytest.fixture
def client(engine: Engine, overrides: Overrides) -> Iterator[TestClient]:
    app = control_plane_app({dependencies.engine: lambda: engine, **overrides})
    with TestClient(app, base_url=LOCAL) as client:
        yield client


def create_project(client: TestClient, **fields: object) -> dict[str, Any]:
    response = client.post(PROJECTS, json={**DEMO, **fields})
    assert response.status_code == 201, response.text
    return response.json()


def insert_project(engine: Engine, state: ProjectState = "active") -> UUID:
    with Session(engine) as session:
        project = ProjectRecord(
            **DEMO, description="", state=state, max_sandboxes=1, harness_version="0.1.0"
        )
        session.add(project)
        session.commit()
        return project.id


def set_state(engine: Engine, project_id: UUID | str, state: ProjectState) -> None:
    with engine.begin() as connection:
        connection.execute(
            update(ProjectRecord).where(ProjectRecord.id == project_id).values(state=state)
        )


Reply = Callable[[list[ModelMessage], AgentInfo], str | ToolCallPart]


def replying(reply: Reply) -> FunctionModel:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        answer = reply(messages, info)
        return ModelResponse(parts=[TextPart(answer) if isinstance(answer, str) else answer])

    async def stream(
        messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        answer = reply(messages, info)
        if isinstance(answer, str):
            yield answer
            return
        yield {
            0: DeltaToolCall(
                name=answer.tool_name,
                json_args=answer.args_as_json_str(),
                tool_call_id=answer.tool_call_id,
            )
        }

    return FunctionModel(respond, stream_function=stream, model_name="local-coder")


def scripted(steps: list[ToolCallPart], final: str) -> FunctionModel:
    def reply(messages: list[ModelMessage], _info: AgentInfo) -> str | ToolCallPart:
        made = [
            part for message in messages for part in message.parts if isinstance(part, ToolCallPart)
        ]
        return steps[len(made)] if len(made) < len(steps) else final

    return replying(reply)


class ClosingLocalWorkspace(LocalWorkspaceBackend):
    def __init__(self, root: Path, closed: list[bool]) -> None:
        super().__init__(root)
        self._closed = closed

    async def aclose(self) -> None:
        self._closed.append(True)


@dataclass
class FakeSandboxRunner:
    root: Path
    asked: list[WorkspaceRef | None] = field(default_factory=list)
    closed: list[bool] = field(default_factory=list)

    def workspace(self, last_used: WorkspaceRef | None) -> ClosingLocalWorkspace:
        self.asked.append(last_used)
        self.root.mkdir(parents=True, exist_ok=True)
        return ClosingLocalWorkspace(self.root, self.closed)


def capabilities_in(root: Path, runner: SandboxRunner | None = None) -> CapabilityRegistry:
    """The project's capabilities, with the code stored in root/repository.

    The sandbox is a local one in root/sandbox unless a runner is given.
    """
    return project_capabilities(
        runner or FakeSandboxRunner(root / "sandbox"),
        FileRepositoryStore(root / "repository"),
        InMemoryWorkLogStore(),
    )


DRAFT_TIMEOUT = timedelta(hours=1)


def tool_registry(graph_path: Path = Path("unused.sqlite")) -> ToolRegistry:
    """The project's tools; a graph read only when a tool reads it."""
    return project_tools(SqliteWorkGraph(graph_path), lambda: DRAFT_TIMEOUT)
