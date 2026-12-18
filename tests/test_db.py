from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from asf_control_plane import dependencies
from asf_control_plane.db import create_db_engine
from conftest import LOCAL, control_plane_app
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

UNREACHABLE = "postgresql+psycopg://asf:x@127.0.0.1:1/asf"


@contextmanager
def client_for(url: str) -> Iterator[TestClient]:
    engine = create_db_engine(url)
    with TestClient(
        control_plane_app({dependencies.engine: lambda: engine}), base_url=LOCAL
    ) as client:
        yield client


def test_migrations_reach_head(alembic_config: Config, database_url: str) -> None:
    command.upgrade(alembic_config, "head")
    with create_db_engine(database_url).connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == ScriptDirectory.from_config(alembic_config).get_current_head()


def test_migrations_match_the_entities(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")
    command.check(alembic_config)


def run_sql(database_url: str, *statements: str) -> None:
    engine = create_db_engine(database_url)
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
    engine.dispose()


def test_migrations_downgrade_and_upgrade_again(alembic_config: Config, database_url: str) -> None:
    command.upgrade(alembic_config, "head")
    run_sql(database_url, "TRUNCATE projects CASCADE")
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")


def test_downgrade_waits_until_no_project_is_changing_state(
    alembic_config: Config, database_url: str
) -> None:
    command.upgrade(alembic_config, "head")
    run_sql(
        database_url,
        "TRUNCATE projects CASCADE",
        "INSERT INTO projects (id, slug, name, description, state, max_sandboxes, harness_version)"
        " VALUES (gen_random_uuid(), 'demo', 'Demo', '', 'deleting', 1, '0.1.0')",
    )
    try:
        with pytest.raises(DBAPIError, match="still changing state"):
            command.downgrade(alembic_config, "base")
    finally:
        run_sql(database_url, "TRUNCATE projects CASCADE")


def test_migrations_can_be_generated_as_sql(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "base:head", sql=True)
    command.downgrade(alembic_config, "head:base", sql=True)


def test_ready_when_the_database_answers(database_url: str) -> None:
    with client_for(database_url) as client:
        response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_not_ready_when_the_database_is_down() -> None:
    with client_for(UNREACHABLE) as client:
        response = client.get("/readyz")
    assert response.status_code == 503
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["detail"] == "The database check failed."


def test_not_ready_on_any_database_error() -> None:
    class ExhaustedPoolSession:
        def execute(self, *_args: object) -> None:
            raise PoolTimeoutError

    app = control_plane_app({dependencies.get_session: ExhaustedPoolSession})
    with TestClient(app, base_url=LOCAL) as client:
        response = client.get("/readyz")
    assert response.status_code == 503
