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
    # Users often type their answer rather than pick an option; read as a decline, the model would
    # make its own choice instead.
    superseded=(
        "The user didn't pick an option and wrote the message that follows instead; it may answer "
        "this question in their own words."
    ),
    docs={
        "description": "Pydantic AI Harness `AskUser`",
        "url": "https://pydantic.dev/docs/ai/harness/ask-user/",
    },
)

DUPLICATE = "Two kinds of interaction ask with the tool {tool_name!r}."


def _by_tool(*kinds: Interaction) -> dict[str, Interaction]:
    by_tool: dict[str, Interaction] = {}
    for kind in kinds:
        if kind.tool_name in by_tool:
            raise ValueError(DUPLICATE.format(tool_name=kind.tool_name))
        by_tool[kind.tool_name] = kind
    return by_tool


INTERACTIONS = _by_tool(ASK_USER)
