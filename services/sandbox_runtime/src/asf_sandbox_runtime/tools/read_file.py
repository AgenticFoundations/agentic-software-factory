"""Tool: read a text file."""

from pathlib import Path

from asf_tool_registry import ReadFileRequest, ReadFileResult

from asf_sandbox_runtime.workspace import ActionError, resolve


def read_file(root: Path, action: ReadFileRequest) -> ReadFileResult:
    path = resolve(root, action.path)
    if not path.exists():
        raise ActionError("not_found", action.path)
    if not path.is_file():
        raise ActionError("not_a_file", action.path)
    with path.open("rb") as f:
        data = f.read(action.max_bytes + 1)
    content = data[: action.max_bytes].decode(errors="replace")
    return ReadFileResult(path=action.path, content=content, truncated=len(data) > action.max_bytes)
