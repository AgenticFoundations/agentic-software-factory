from typing import Annotated, Literal

from pydantic import Field

# Must match the names the runtime's capability registry holds.
CapabilityName = Literal["chat", "code_read", "code_write"]
CHAT: CapabilityName = "chat"
CODE_READ: CapabilityName = "code_read"
CODE_WRITE: CapabilityName = "code_write"

CapabilityNames = Annotated[
    list[CapabilityName],
    Field(
        description="What the agent can do; each capability brings its own tools.",
        examples=[["chat"]],
    ),
]
