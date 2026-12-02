"""Build a PydanticAI model for a role.

Model calls, tool-call validation and retries are handled by PydanticAI.
"""

from openai import AsyncOpenAI
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from asf_model_client.config import AppConfig


def build_model(config: AppConfig, role: str = "default") -> OpenAIChatModel:
    client = AsyncOpenAI(
        base_url=config.llm.base_url,
        api_key=config.llm.api_key,
        timeout=config.llm.timeout_s,
        max_retries=config.llm.max_retries,
    )
    return OpenAIChatModel(config.model_for(role), provider=OpenAIProvider(openai_client=client))
