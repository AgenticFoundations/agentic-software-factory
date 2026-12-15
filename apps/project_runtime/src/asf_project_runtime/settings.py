from functools import lru_cache
from uuid import UUID

from pydantic import Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Characters of command output the runtime keeps, so one command can't flood the caller (or a
# prompt later).
MAX_OUTPUT = 64 * 1024


class Settings(BaseSettings):
    """The runtime's configuration; every field defaults, so it runs bare outside a project."""

    model_config = SettingsConfigDict(env_prefix="ASF_")

    config_path: str = "config/asf.yaml"
    agents_path: str | None = None


class SandboxServiceSettings(BaseSettings):
    """The sandbox service and the project the runtime serves; all unset outside a project."""

    # No input in errors: a missing field would otherwise print the key next to it.
    model_config = SettingsConfigDict(env_prefix="ASF_SANDBOX_", hide_input_in_errors=True)

    api_url: HttpUrl | None = None
    api_key: SecretStr | None = None
    # The Host header to send when the API sits behind an ingress that routes by host name and is
    # reached by another address (development).
    api_host: str | None = None
    project_id: UUID | None = Field(default=None, validation_alias="ASF_PROJECT_ID")


@lru_cache
def get_sandbox_settings() -> SandboxServiceSettings:
    return SandboxServiceSettings()
