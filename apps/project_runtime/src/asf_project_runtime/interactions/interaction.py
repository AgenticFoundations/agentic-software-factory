"""A kind of interaction with the user: an agent asks, the user answers, instead of a tool running.

Asking ends the run with the call open. The user's client shows the request and sends the user's
response in a later run, which checks it against the call and turns it into the tool result the
model reads.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import TypeAdapter
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.messages import ToolCallPart


@dataclass(frozen=True)
class Interaction:
    tool_name: str
    # Brings the tool the agent asks with; a call to it must end the run with the call open.
    capability: Callable[[], AbstractCapability[Any]]
    # What the user is asked, and what they send back; both are published for clients.
    request: TypeAdapter[Any]
    response: TypeAdapter[Any]
    # The tool result for a response; raises `ValueError` when it doesn't fit the call.
    to_result: Callable[[ToolCallPart, Any], object]
    # The tool result when the user declines.
    declined: object
    # The tool result when the user wrote a new message instead of responding.
    superseded: object
    docs: dict[str, str]

    def result(self, call: ToolCallPart, response: str | None) -> object:
        """The tool result for the user's response to `call`, given as JSON; `None` declines."""
        if response is None:
            return self.declined
        return self.to_result(call, self.response.validate_json(response))
