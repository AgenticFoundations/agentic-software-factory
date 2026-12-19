import os
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from contextlib import ExitStack, asynccontextmanager
from dataclasses import dataclass, field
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
from asf_project_runtime.main import create_app as create_runtime_app
from asf_project_runtime.sandboxes.base import RunResult, SandboxWorkspace
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.workspaces import LocalWorkspaceBackend
from sqlalchemy import Engine, text, update
from sqlalchemy.orm import Session
from testcontainers.community.postgres import PostgresContainer

ALEMBIC_INI = "apps/control_plane/alembic.ini"
LOCAL = "http://localhost"
PROJECTS = "/api/v1/projects"
DEMO = {"slug": "demo", "name": "Demo"}
# CI puts the pinned bd on PATH; developers install it with brew.
BD_BIN = os.environ.get("BD_BIN", "bd")

Overrides = Mapping[Callable[..., Any], Callable[..., Any]]
Start = Callable[[FastAPI], TestClient]


def unused() -> None:
    pass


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


def scripted(steps: list[ToolCallPart], final: str) -> FunctionModel:
    def fn(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        made = [
            part for message in messages for part in message.parts if isinstance(part, ToolCallPart)
        ]
        if len(made) < len(steps):
            return ModelResponse(parts=[steps[len(made)]])
        return ModelResponse(parts=[TextPart(final)])

    return FunctionModel(fn, model_name="local-coder")


@dataclass
class FakeSandboxRunner:
    root: Path
    error: Exception | None = None
    picked: list[str | None] = field(default_factory=list)
    closed: list[bool] = field(default_factory=list)

    @asynccontextmanager
    async def workspace(self, sandbox_id: str | None) -> AsyncIterator[SandboxWorkspace]:
        if self.error is not None:
            raise self.error
        self.picked.append(sandbox_id)
        self.root.mkdir(parents=True, exist_ok=True)
        try:
            yield SandboxWorkspace(sandbox_id="sandbox-1", backend=LocalWorkspaceBackend(self.root))
        finally:
            self.closed.append(True)

    async def run(self, sandbox_id: str | None, command: str, timeout_seconds: int) -> RunResult:
        del sandbox_id, command, timeout_seconds
        raise AssertionError
