"""Tool: list files and folders (`.git` and caches skipped)."""

from pathlib import Path

from asf_tool_registry import FileEntry, ListFilesRequest, ListFilesResult

from asf_sandbox_runtime.workspace import ActionError, resolve

SKIPPED_DIRS = {".git", "__pycache__", ".pytest_cache"}


def list_files(root: Path, action: ListFilesRequest) -> ListFilesResult:
    base = resolve(root, action.path)
    if not base.is_dir():
        raise ActionError("not_a_directory", action.path)
    real_root = root.resolve()
    found: list[FileEntry] = []
    pending = [base]
    while pending:
        for child in sorted(pending.pop().iterdir()):
            if child.name in SKIPPED_DIRS:
                continue
            is_dir = child.is_dir() and not child.is_symlink()
            size = 0 if is_dir else child.lstat().st_size
            found.append(
                FileEntry(path=str(child.relative_to(real_root)), is_dir=is_dir, size=size)
            )
            if is_dir and action.recursive:
                pending.append(child)
    found.sort(key=lambda entry: entry.path)
    return ListFilesResult(
        entries=found[: action.max_entries], truncated=len(found) > action.max_entries
    )
