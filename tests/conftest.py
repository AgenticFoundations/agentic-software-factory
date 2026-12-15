import os
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from asf_control_plane.db import create_db_engine
from asf_control_plane.dependencies import get_engine
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import ExecWaitStrategy

ALEMBIC_INI = "apps/control_plane/alembic.ini"
DOLT_IMAGE = "dolthub/dolt-sql-server:2.8.4"
DOLT_ROOT_PASSWORD = os.environ.get("DOLT_ROOT_PASSWORD", "test-password")
# CI puts the pinned bd on PATH; developers install it with brew.
BD_BIN = os.environ.get("BD_BIN", "bd")


def bd_env(password: str) -> dict[str, str]:
    # Only what bd itself needs: a developer's real work-graph variables are never inherited.
    return {
        "HOME": os.environ["HOME"],
        "PATH": os.environ["PATH"],
        "BEADS_DOLT_PASSWORD": password,
    }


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
def client(engine: Engine) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: engine
    return TestClient(app, base_url="http://localhost")


@pytest.fixture(scope="session")
def dolt_server() -> Iterator[tuple[str, int, str]]:
    with (
        DockerContainer(DOLT_IMAGE)
        .with_exposed_ports(3306)
        .with_env("DOLT_ROOT_PASSWORD", DOLT_ROOT_PASSWORD)
        .with_env("DOLT_ROOT_HOST", "%")
        # An open port alone races the server's startup; a query proves it answers.
        .waiting_for(ExecWaitStrategy(["dolt", "sql", "-q", "select 1"])) as dolt
    ):
        yield (
            dolt.get_container_host_ip(),
            int(dolt.get_exposed_port(3306)),
            DOLT_ROOT_PASSWORD,
        )


@pytest.fixture
def beads_workspace(dolt_server: tuple[str, int, str], tmp_path: Path) -> Iterator[Path]:
    host, port, password = dolt_server
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    db_name = f"test_{time.monotonic_ns()}"
    result = subprocess.run(
        [
            BD_BIN,
            "init",
            "--server",
            "--external",
            "--server-host",
            host,
            "--server-port",
            str(port),
            "--server-user",
            "root",
            "--database",
            db_name,
            "--prefix",
            "t",
            "--non-interactive",
        ],
        cwd=workspace,
        capture_output=True,
        timeout=60,
        env=bd_env(password),
    )
    if result.returncode != 0:
        msg = f"bd init failed: {result.stderr.decode()}"
        raise RuntimeError(msg)
    yield workspace
