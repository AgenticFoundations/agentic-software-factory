from typing import Annotated, Literal

from pydantic import Field

# Must match the names the runtime's tool registry holds.
ToolName = Literal["get_current_time"]
GET_CURRENT_TIME: ToolName = "get_current_time"

ToolNames = Annotated[
    list[ToolName],
    Field(
        description="Single tools the agent may call, besides those its capabilities bring.",
        examples=[["get_current_time"]],
    ),
]
