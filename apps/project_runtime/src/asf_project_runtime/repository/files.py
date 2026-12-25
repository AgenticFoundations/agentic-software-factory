import asyncio
import json
import re
from pathlib import Path

from asf_project_runtime.repository.base import RepositoryStore
from asf_project_runtime.repository.errors import RepositoryChangedError

HEADS = "heads.json"
# Commits are named by the sandbox, which the runtime doesn't trust: a file is named only by a
# SHA-1 or SHA-256 commit id.
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
NOT_A_COMMIT = "Not a commit id: {commit!r}."


class FileRepositoryStore(RepositoryStore):
    def __init__(self, root: Path) -> None:
        self._root = root
        # Checking a branch's head and moving it are one step.
        self._lock = asyncio.Lock()

    async def head(self, branch: str) -> str | None:
        return (await asyncio.to_thread(self._heads)).get(branch)

    async def bundle(self, commit: str) -> bytes:
        return await asyncio.to_thread(self._bundle_path(commit).read_bytes)

    async def save(self, branch: str, commit: str, bundle: bytes, *, parent: str | None) -> None:
        path = self._bundle_path(commit)
        async with self._lock:
            heads = await asyncio.to_thread(self._heads)
            if heads.get(branch) != parent:
                raise RepositoryChangedError
            # The bundle first, so a head always names one.
            await asyncio.to_thread(_write, path, bundle)
            heads[branch] = commit
            await asyncio.to_thread(_write, self._root / HEADS, json.dumps(heads).encode())

    def _heads(self) -> dict[str, str]:
        path = self._root / HEADS
        return json.loads(path.read_bytes()) if path.exists() else {}

    def _bundle_path(self, commit: str) -> Path:
        if not COMMIT.fullmatch(commit):
            raise ValueError(NOT_A_COMMIT.format(commit=commit))
        return self._root / "bundles" / f"{commit}.bundle"


def _write(path: Path, data: bytes) -> None:
    # Whole or not at all: a crash midway leaves the file as it was.
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.partial")
    partial.write_bytes(data)
    partial.replace(path)
