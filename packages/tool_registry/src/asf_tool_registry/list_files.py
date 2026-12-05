"""Tool: list files and folders."""

from typing import Literal

from pydantic import BaseModel, Field

from asf_tool_registry.common import RelativePath


class ListFilesRequest(BaseModel):
    """List files and folders under a workspace path. `.git` and caches are skipped."""

    op: Literal["list"] = Field(
        default="list", description="Action type (set automatically).", examples=["list"]
    )
    path: RelativePath = "."
    recursive: bool = Field(default=False, description="Include nested folders.", examples=[True])
    max_entries: int = Field(
        default=1000,
        gt=0,
        le=10_000,
        description="Return at most this many entries.",
        examples=[1000],
    )


class FileEntry(BaseModel):
    """One file or folder."""

    path: str = Field(description="Path relative to the workspace root.", examples=["src/app.py"])
    is_dir: bool = Field(description="True for folders.", examples=[False])
    size: int = Field(description="Size in bytes (0 for folders).", examples=[12])


class ListFilesResult(BaseModel):
    """Result of a listing, sorted by path."""

    entries: list[FileEntry] = Field(
        description="Files and folders found.",
        examples=[[{"path": "src/app.py", "is_dir": False, "size": 12}]],
    )
    truncated: bool = Field(
        description="True if more than `max_entries` existed.", examples=[False]
    )
