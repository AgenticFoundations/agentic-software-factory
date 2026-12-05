"""Tool: create or overwrite a text file."""

from typing import Literal

from pydantic import BaseModel, Field

from asf_tool_registry.common import MAX_OUTPUT_BYTES, RelativePath


class WriteFileRequest(BaseModel):
    """Create or overwrite a text file in the workspace. Missing folders are created."""

    op: Literal["write"] = Field(
        default="write", description="Action type (set automatically).", examples=["write"]
    )
    path: RelativePath
    content: str = Field(
        max_length=MAX_OUTPUT_BYTES, description="Full new file text.", examples=["print('hi')\n"]
    )


class WriteFileResult(BaseModel):
    """Outcome of a write."""

    path: str = Field(description="The path that was written.", examples=["src/app.py"])
    bytes_written: int = Field(description="Size of the file after writing.", examples=[12])
