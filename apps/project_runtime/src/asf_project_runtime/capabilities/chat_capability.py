from typing import Any, ClassVar

from pydantic_ai.capabilities import CombinedCapability
from pydantic_ai_harness.ask_user import TOOL_NAME, AskUser


class ChatCapability(CombinedCapability[Any]):
    TOOL_NAMES: ClassVar[tuple[str, ...]] = (TOOL_NAME,)

    def __init__(self) -> None:
        # No answerer: the turn ends with the question open; the client answers in the next turn.
        super().__init__([AskUser(answerer=None)])
