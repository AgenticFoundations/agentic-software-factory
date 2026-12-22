from pydantic import TypeAdapter
from pydantic_ai_harness.ask_user import (
    DECLINED,
    TOOL_NAME,
    AskUser,
    AskUserRequest,
    AskUserResponse,
    ask_user_result,
)

from asf_project_runtime.interactions.interaction import Interaction

ASK_USER = Interaction(
    tool_name=TOOL_NAME,
    # No answerer: the run ends with the question open, and a later run takes the answer.
    capability=lambda: AskUser(answerer=None),
    request=TypeAdapter(AskUserRequest),
    response=TypeAdapter(AskUserResponse),
    to_result=lambda call, response: ask_user_result(AskUserRequest.from_tool_call(call), response),
    declined=DECLINED,
    docs={
        "description": "Pydantic AI Harness `AskUser`",
        "url": "https://pydantic.dev/docs/ai/harness/ask-user/",
    },
)

INTERACTIONS: dict[str, Interaction] = {kind.tool_name: kind for kind in (ASK_USER,)}
