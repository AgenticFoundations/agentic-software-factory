from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.profiles import ModelProfile
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from asf_model_client.config import AppConfig


def build_model(config: AppConfig, role: str = "default") -> OpenAIChatModel:
    provider = OpenAIProvider(
        base_url=config.llm.base_url,
        api_key=config.llm.api_key.get_secret_value(),
    )
    settings = ModelSettings(
        timeout=config.limits.request_timeout_seconds,
        max_retries=config.limits.max_retries,
    )
    window = config.limits.context_window
    profile = ModelProfile(context_window=window) if window is not None else None
    return OpenAIChatModel(
        config.model_alias_for(role), provider=provider, settings=settings, profile=profile
    )
