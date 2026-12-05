from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from asf_control_plane.db import create_db_engine
from asf_control_plane.dependencies import get_engine, get_session
from asf_control_plane.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from testcontainers.community.postgres import PostgresContainer

ALEMBIC_INI = "apps/control_plane/alembic.ini"
UNREACHABLE = "postgresql+psycopg://asf:x@127.0.0.1:1/asf?connect_timeout=1"


@pytest.fixture(scope="module")
def database_url() -> Iterator[str]:
    with PostgresContainer("postgres:17-alpine", driver="psycopg") as postgres:
        yield postgres.get_connection_url()


def client_for(url: str) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: create_db_engine(url)
    return TestClient(app, base_url="http://localhost")


def test_migrations_reach_head(database_url: str) -> None:
    config = Config(ALEMBIC_INI)
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    with create_db_engine(database_url).connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == ScriptDirectory.from_config(config).get_current_head()


def test_ready_when_the_database_answers(database_url: str) -> None:
    response = client_for(database_url).get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_not_ready_when_the_database_is_down() -> None:
    response = client_for(UNREACHABLE).get("/readyz")
    assert response.status_code == 503
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["detail"] == "The database is unreachable."


def test_not_ready_on_any_database_error() -> None:
    class ExhaustedPoolSession:
        def execute(self, *_args: object) -> None:
            raise PoolTimeoutError

    app = create_app()
    app.dependency_overrides[get_session] = ExhaustedPoolSession
    response = TestClient(app, base_url="http://localhost").get("/readyz")
    assert response.status_code == 503
