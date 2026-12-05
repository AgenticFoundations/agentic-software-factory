"""What the sandbox helper prints back: the tool's result, or an error."""

from typing import Any, Literal

from pydantic import BaseModel, Field

HelperErrorCode = Literal[
    "invalid_request", "outside_workspace", "not_found", "not_a_file", "not_a_directory"
]


class HelperError(BaseModel):
    """Why the sandbox helper could not do an action."""

    code: HelperErrorCode = Field(description="Machine-readable reason.", examples=["not_found"])
    message: str = Field(description="Human-readable detail.", examples=["src/missing.py"])


class HelperReply(BaseModel):
    """What the sandbox helper prints: exactly one of `result` or `error`."""

    result: dict[str, Any] | None = Field(
        default=None,
        description="The action's result model, as JSON.",
        examples=[{"path": "src/app.py", "bytes_written": 12}],
    )
    error: HelperError | None = Field(default=None, description="Set when the action failed.")
