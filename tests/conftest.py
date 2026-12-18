import os
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from asf_control_plane import dependencies
from asf_control_plane.db import create_db_engine
from asf_control_plane.main import create_app, run_reconciler
from asf_project_runtime.api import dependencies as runtime_dependencies
from asf_project_runtime.main import create_app as create_runtime_app
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from testcontainers.community.postgres import PostgresContainer

ALEMBIC_INI = "apps/control_plane/alembic.ini"
LOCAL = "http://localhost"
# CI puts the pinned bd on PATH; developers install it with brew.
BD_BIN = os.environ.get("BD_BIN", "bd")

Overrides = Mapping[Callable[..., Any], Callable[..., Any]]
Start = Callable[[FastAPI], TestClient]


def unused() -> None:
    """Stands in for a shared object the test never reaches."""


def control_plane_app(overrides: Overrides | None = None) -> FastAPI:
    """The control plane without a database, cluster, gateway, sandbox service or reconciler.

    Start it with `with TestClient(app)`; `overrides` supplies what the test does reach.
    """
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
    """The project runtime without a gateway; start it with `with TestClient(app)`."""
    app = create_runtime_app()
    app.dependency_overrides = {runtime_dependencies.model: unused, **(overrides or {})}
    return app


@pytest.fixture
def start() -> Iterator[Start]:
    """Starts an app until the test ends, building its lifespan dependencies."""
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
