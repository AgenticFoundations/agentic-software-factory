from collections.abc import Iterator

import pytest
from alembic.config import Config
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
