from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class MissingDefaultRoleError(ValueError):
    def __init__(self) -> None:
        super().__init__("role_models must include a 'default' entry")


class LLMGatewaySettings(BaseSettings):
    # No input in errors: a missing field would otherwise print the key next to it.
    model_config = SettingsConfigDict(
        env_prefix="ASF_LLM_", extra="ignore", hide_input_in_errors=True
    )

    base_url: str
    api_key: SecretStr


class ConfigFileSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_")

    config_path: Path = Path("config/asf.yaml")


class CallLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_timeout_seconds: float = 120  # local models can take minutes on long answers
    max_retries: int = 1  # local models: each retry re-runs the whole generation
    # Tokens a request may hold, input and output; unset, agents take 200,000 and compact only
    # once that fills, too late for a smaller local model.
    context_window: int | None = Field(default=None, gt=0)


class ConfigFile(BaseModel):
    # A gateway URL or key put in the file is refused, without echoing it: they belong in the
    # environment only.
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    limits: CallLimits = CallLimits()
    role_models: dict[str, str]

    @field_validator("role_models")
    @classmethod
    def _require_default_role(cls, role_models: dict[str, str]) -> dict[str, str]:
        if "default" not in role_models:
            raise MissingDefaultRoleError
        return role_models

    def model_alias_for(self, role: str) -> str:
        return self.role_models.get(role) or self.role_models["default"]


class AppConfig(ConfigFile):
    llm: LLMGatewaySettings


def load_config() -> AppConfig:
    config_path = ConfigFileSettings.model_validate({}).config_path
    file = ConfigFile.model_validate(yaml.safe_load(config_path.read_text(encoding="utf-8")) or {})
    # model_validate, not the constructor: type checkers accept env-supplied fields.
    return AppConfig.model_validate({**dict(file), "llm": LLMGatewaySettings.model_validate({})})
