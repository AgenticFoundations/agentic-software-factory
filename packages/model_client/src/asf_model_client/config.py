"""Model config.

- Role -> model alias and call limits come from a YAML file (e.g. config/asf.yaml).
- Gateway URL and key come only from the environment (ASF_LLM_*), never from YAML.
"""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

YAML_KEYS = {"limits", "role_models"}


class LLMGatewaySettings(BaseSettings):
    """Where the LLM gateway is and how to authenticate. Read from ASF_LLM_* only."""

    model_config = SettingsConfigDict(env_prefix="ASF_LLM_", extra="ignore")

    base_url: str
    api_key: SecretStr


class CallLimits(BaseModel):
    """Per-call limits for model requests."""

    model_config = ConfigDict(extra="forbid")

    request_timeout_seconds: float = 120
    max_retries: int = 1  # local models: each retry re-runs the whole generation


class AppConfig(BaseModel):
    llm: LLMGatewaySettings
    limits: CallLimits = CallLimits()
    role_models: dict[str, str]

    @field_validator("role_models")
    @classmethod
    def _require_default_role(cls, role_models: dict[str, str]) -> dict[str, str]:
        if "default" not in role_models:
            raise ValueError("role_models must include a 'default' entry")
        return role_models

    def model_alias_for(self, role: str) -> str:
        """Model alias for a role. Unknown roles use the default role's alias."""
        return self.role_models.get(role) or self.role_models["default"]


def load_config(config_path: str | Path, env_file: str | Path | None = None) -> AppConfig:
    """Load config. `env_file` is opt-in: the package never reads a .env implicitly."""
    raw = yaml.safe_load(Path(config_path).read_text()) or {}
    unknown = set(raw) - YAML_KEYS
    if unknown:
        raise ValueError(
            f"Unknown keys in {config_path}: {sorted(unknown)}. "
            "Gateway URL and key belong in the environment (ASF_LLM_*), not YAML."
        )
    llm = LLMGatewaySettings(_env_file=env_file)  # type: ignore[call-arg]
    return AppConfig.model_validate(
        {
            "llm": llm,
            "limits": raw.get("limits") or {},
            "role_models": raw.get("role_models") or {},
        }
    )
