from pathlib import Path
from uuid import UUID

import asf_logging.config
from pydantic import Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class LogSettings(asf_logging.config.LogSettings):
    # The sandbox SDK logs upstream error bodies at warning level; failures are logged by kind
    # instead.
    levels: dict[str, asf_logging.config.LogLevel] = Field(
        default_factory=lambda: {"opensandbox": "ERROR"}
    )


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_")

    # Unset when the runtime runs outside a project (locally), which then has no agents.
    agents_path: Path | None = None


class SandboxServiceSettings(BaseSettings):
    # No input in errors: a missing field would otherwise print the key next to it.
    model_config = SettingsConfigDict(env_prefix="ASF_SANDBOX_", hide_input_in_errors=True)

    api_url: HttpUrl | None = None
    api_key: SecretStr | None = None
    # The Host header to send when the API sits behind an ingress that routes by host name and is
    # reached by another address (development).
    api_host: str | None = None
    project_id: UUID | None = Field(default=None, validation_alias="ASF_PROJECT_ID")


class ChatSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_")

    # Unset outside a project (locally): conversations then live in memory and end with the process.
    data_path: Path | None = None
