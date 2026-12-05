from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_DATABASE_")

    url: SecretStr


class Base(DeclarativeBase):
    pass


def create_db_engine(url: str) -> Engine:
    # pre_ping replaces connections dropped by a database restart or failover, instead of
    # failing the next request on them.
    return create_engine(url, pool_pre_ping=True)
