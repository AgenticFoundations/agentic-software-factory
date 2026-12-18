from asf_model_client import translate_model_errors
from pydantic_ai import Agent
from pydantic_ai.agent import AgentRunResult
from pydantic_ai.models import Model

from asf_control_plane.llm.schemas import PingRequest


async def ping_model(model: Model, request: PingRequest) -> AgentRunResult[str]:
    with translate_model_errors():
        return await Agent(model).run(
            request.prompt, model_settings={"max_tokens": request.max_tokens}
        )
