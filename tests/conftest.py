from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from asf_control_plane import web
from testcontainers.community.postgres import PostgresContainer

ALEMBIC_INI = "apps/control_plane/alembic.ini"


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    with PostgresContainer("postgres:17-alpine", driver="psycopg") as postgres:
        yield postgres.get_connection_url()


@pytest.fixture
def alembic_config(database_url: str) -> Config:
    config = Config(ALEMBIC_INI)
    config.set_main_option("sqlalchemy.url", database_url)
    return config


@pytest.fixture(autouse=True)
def no_web_ui(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # A locally built web UI would catch paths that tests expect the API to answer.
    monkeypatch.setattr(web, "WEB_DIR", tmp_path / "no-web-ui")
