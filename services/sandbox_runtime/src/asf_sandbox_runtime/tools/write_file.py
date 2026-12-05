"""Tool: create or overwrite a text file."""

from pathlib import Path

from asf_tool_registry import WriteFileRequest, WriteFileResult

from asf_sandbox_runtime.workspace import ActionError, resolve


def write_file(root: Path, action: WriteFileRequest) -> WriteFileResult:
    path = resolve(root, action.path)
    if path.is_dir():
        raise ActionError("not_a_file", action.path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = action.content.encode()
    path.write_bytes(data)
    return WriteFileResult(path=action.path, bytes_written=len(data))
