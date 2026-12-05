"""Tool: read a text file."""

from typing import Literal

from pydantic import BaseModel, Field

from asf_tool_registry.common import MAX_OUTPUT_BYTES, RelativePath


class ReadFileRequest(BaseModel):
    """Read a text file from the workspace."""

    op: Literal["read"] = Field(
        default="read", description="Action type (set automatically).", examples=["read"]
    )
    path: RelativePath
    max_bytes: int = Field(
        default=256_000,
        gt=0,
        le=MAX_OUTPUT_BYTES,
        description="Return at most this many bytes from the start of the file.",
        examples=[256_000],
    )


class ReadFileResult(BaseModel):
    """A file's text content."""

    path: str = Field(description="The path that was read.", examples=["src/app.py"])
    content: str = Field(
        description="File text, UTF-8 (invalid bytes replaced).", examples=["print('hi')\n"]
    )
    truncated: bool = Field(
        description="True if the file was longer than `max_bytes`.", examples=[False]
    )
