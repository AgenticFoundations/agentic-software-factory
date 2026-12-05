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
    # Without connect_timeout, a silent database host holds a server thread for minutes.
    return create_engine(
        url, pool_pre_ping=True, connect_args={"connect_timeout": 5}, hide_parameters=True
    )
