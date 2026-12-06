from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_DATABASE_")

    url: SecretStr


class Base(DeclarativeBase):
    # Named constraints, so migrations can alter or drop them by a predictable name.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def create_db_engine(url: str) -> Engine:
    # Without connect_timeout, a silent database host holds a server thread for minutes.
    return create_engine(
        url, pool_pre_ping=True, connect_args={"connect_timeout": 5}, hide_parameters=True
    )
