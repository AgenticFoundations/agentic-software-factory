"""Config: roles and timeouts from YAML, endpoint and key from the environment or .env."""

from pathlib import Path

import yaml
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_LLM_", env_file=".env", extra="ignore")

    base_url: str
    api_key: str
    timeout_s: float = 120
    max_retries: int = 5


class AppConfig(BaseModel):
    llm: LLMConfig
    roles: dict[str, str]

    def model_for(self, role: str) -> str:
        return self.roles.get(role, self.roles["default"])


def load_config(path: str | Path, env_file: str | Path | None = ".env") -> AppConfig:
    raw = yaml.safe_load(Path(path).read_text())
    llm = LLMConfig(_env_file=env_file, **raw.get("llm", {}))  # type: ignore[call-arg]
    return AppConfig(llm=llm, roles=raw["roles"])
