from datetime import timedelta
from pathlib import Path
from uuid import UUID

import asf_logging.config
from asf_contracts.project import load_project_settings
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
    # Unset outside a project, which then waits the control plane's default.
    project_settings_path: Path | None = None


class SandboxServiceSettings(BaseSettings):
    # No input in errors: a missing field would otherwise print the key next to it.
    model_config = SettingsConfigDict(env_prefix="ASF_SANDBOX_", hide_input_in_errors=True)

    api_url: HttpUrl | None = None
    api_key: SecretStr | None = None
    # The Host header to send when the API sits behind an ingress that routes by host name and is
    # reached by another address (development).
    api_host: str | None = None
    project_id: UUID | None = Field(default=None, validation_alias="ASF_PROJECT_ID")


class DataSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_")

    # The runtime's own volume; everything the runtime keeps lives on it.
    data_path: Path


class ConcurrencySettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_")

    max_runs_at_once: int = Field(default=1, ge=1)
    # Model requests at once across chats and the work loop: the gateway's local model serves
    # one at a time.
    max_model_requests_at_once: int = Field(default=1, ge=1)


DEFAULT_DRAFT_TIMEOUT = timedelta(minutes=60)


def requirements_draft_timeout(settings_file: Path | None) -> timedelta:
    # Read on each use: the control plane rewrites the file when the project's settings change.
    if settings_file is None:
        return DEFAULT_DRAFT_TIMEOUT
    settings = load_project_settings(settings_file.read_text(encoding="utf-8"))
    return timedelta(minutes=settings.requirements_draft_timeout_minutes)
