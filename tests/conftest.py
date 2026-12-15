import asyncio
import os
import shutil
import socket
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
from testcontainers.core.wait_strategies import WaitStrategy, WaitStrategyTarget

ALEMBIC_INI = "apps/control_plane/alembic.ini"
DOLT_IMAGE = "dolthub/dolt-sql-server:2.8.4"
DOLT_ROOT_PASSWORD = os.environ.get("DOLT_ROOT_PASSWORD", "test-password")
BD_BIN = shutil.which("bd") or "bd"


class PortOpenWaitStrategy(WaitStrategy):
    """Wait until a TCP port on the container accepts connections."""

    def __init__(self, port: int) -> None:
        super().__init__()
        self._port = port

    def wait_until_ready(self, container: WaitStrategyTarget) -> None:
        def check() -> bool:
            sock: socket.socket | None = None
            try:
                sock = socket.create_connection(
                    (container.get_container_host_ip(), container.get_exposed_port(self._port)),
                    timeout=1,
                )
            except OSError:
                return False
            finally:
                if sock is not None:
                    sock.close()
            return True

        if not self._poll(check):
            msg = f"Port {self._port} did not open in time"
            raise TimeoutError(msg)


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
    with DockerContainer(DOLT_IMAGE) as dolt:
        dolt.with_exposed_ports(3306)
        dolt.with_env("DOLT_ROOT_PASSWORD", DOLT_ROOT_PASSWORD)
        dolt.with_env("DOLT_ROOT_HOST", "%")
        dolt.waiting_for(PortOpenWaitStrategy(3306))
        dolt.start()
        yield (
            dolt.get_container_host_ip(),
            dolt.get_exposed_port(3306),
            DOLT_ROOT_PASSWORD,
        )


@pytest.fixture
def beads_workspace(dolt_server: tuple[str, int, str], tmp_path: Path) -> Iterator[Path]:
    host, port, password = dolt_server
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    db_name = f"test_{time.monotonic_ns()}"

    async def init() -> None:
        proc = await asyncio.create_subprocess_exec(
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
            cwd=str(workspace),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "BEADS_DOLT_PASSWORD": password},
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0:
            msg = f"bd init failed: {stderr.decode()}"
            raise RuntimeError(msg)

    asyncio.run(init())
    yield workspace
