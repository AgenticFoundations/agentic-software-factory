"""Sandbox tools, one file each. `perform` routes an action to its tool."""

from pathlib import Path

from asf_tool_registry import (
    ListFilesRequest,
    ReadFileRequest,
    RunCommandRequest,
    ToolRequest,
    WriteFileRequest,
)
from pydantic import BaseModel

from asf_sandbox_runtime.tools.list_files import list_files
from asf_sandbox_runtime.tools.read_file import read_file
from asf_sandbox_runtime.tools.run_command import run_command
from asf_sandbox_runtime.tools.write_file import write_file


def perform(root: Path, action: ToolRequest) -> BaseModel:
    """Run one action against the workspace at `root`."""
    match action:
        case RunCommandRequest():
            return run_command(root, action)
        case ReadFileRequest():
            return read_file(root, action)
        case WriteFileRequest():
            return write_file(root, action)
        case ListFilesRequest():
            return list_files(root, action)
