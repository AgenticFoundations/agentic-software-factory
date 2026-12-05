"""Tools the agent can call. One file per tool: `<Tool>Request` in, `<Tool>Result` out.

The runtime sends a request to the sandbox helper (JSON over Kubernetes exec) and gets a
`HelperReply` back. Paths are relative to the sandbox workspace. Pydantic only: the helper
inside the sandbox imports this package.
"""

from typing import Annotated

from pydantic import BaseModel, Field

from asf_tool_registry.helper_reply import HelperError, HelperErrorCode, HelperReply
from asf_tool_registry.list_files import FileEntry, ListFilesRequest, ListFilesResult
from asf_tool_registry.read_file import ReadFileRequest, ReadFileResult
from asf_tool_registry.run_command import RunCommandRequest, RunCommandResult
from asf_tool_registry.write_file import WriteFileRequest, WriteFileResult

ToolRequest = Annotated[
    RunCommandRequest | ReadFileRequest | WriteFileRequest | ListFilesRequest,
    Field(discriminator="op"),
]

# Tool name (what the agent calls) -> (request model, result model).
TOOLS: dict[str, tuple[type[BaseModel], type[BaseModel]]] = {
    "run_command": (RunCommandRequest, RunCommandResult),
    "read_file": (ReadFileRequest, ReadFileResult),
    "write_file": (WriteFileRequest, WriteFileResult),
    "list_files": (ListFilesRequest, ListFilesResult),
}
RESULT_TYPES = {request: result for request, result in TOOLS.values()}

__all__ = [
    "RESULT_TYPES",
    "TOOLS",
    "RunCommandResult",
    "ReadFileResult",
    "FileEntry",
    "ListFilesResult",
    "HelperError",
    "HelperErrorCode",
    "HelperReply",
    "ListFilesRequest",
    "ReadFileRequest",
    "RunCommandRequest",
    "ToolRequest",
    "WriteFileRequest",
    "WriteFileResult",
]
