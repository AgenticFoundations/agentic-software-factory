from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

YAML_KEYS = {"limits", "role_models"}


class UnknownConfigKeysError(ValueError):
    def __init__(self, path: Path, keys: set[str]) -> None:
        super().__init__(
            f"Unknown keys in {path}: {sorted(keys)}. "
            "Gateway URL and key belong in the environment (ASF_LLM_*), not YAML."
        )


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


class AppConfig(BaseModel):
    llm: LLMGatewaySettings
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


def load_config() -> AppConfig:
    config_path = ConfigFileSettings.model_validate({}).config_path
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    unknown = set(raw) - YAML_KEYS
    if unknown:
        raise UnknownConfigKeysError(config_path, unknown)
    return AppConfig.model_validate(
        {
            # model_validate, not the constructor: type checkers accept env-supplied fields.
            "llm": LLMGatewaySettings.model_validate({}),
            "limits": raw.get("limits") or {},
            "role_models": raw.get("role_models") or {},
        }
    )
