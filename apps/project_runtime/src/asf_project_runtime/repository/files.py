import asyncio
import json
from pathlib import Path

from asf_project_runtime.repository.base import COMMIT, RepositoryStore
from asf_project_runtime.repository.errors import NotACommitError, RepositoryChangedError

HEADS = "heads.json"
BUNDLES = "bundles"


class FileRepositoryStore(RepositoryStore):
    def __init__(self, root: Path) -> None:
        self._root = root
        # Checking a branch's head and moving it are one step.
        self._lock = asyncio.Lock()

    async def head(self, branch: str) -> str | None:
        return (await asyncio.to_thread(self._heads)).get(branch)

    async def bundle(self, commit: str) -> bytes:
        try:
            return await asyncio.to_thread(self._bundle_path(commit).read_bytes)
        except FileNotFoundError as exc:
            raise RepositoryChangedError from exc

    async def save(
        self, branch: str, commit: str, bundle: bytes, *, expected_head: str | None
    ) -> None:
        async with self._lock:
            await asyncio.to_thread(self._save, branch, commit, bundle, expected_head)

    def _save(self, branch: str, commit: str, bundle: bytes, expected_head: str | None) -> None:
        path = self._bundle_path(commit)
        heads = self._heads()
        if heads.get(branch) != expected_head:
            raise RepositoryChangedError
        # Named by its commit, an existing bundle is already right: a sandbox can't replace it.
        # Written before the head, so a head always names one.
        if not path.exists():
            _write(path, bundle)
        heads[branch] = commit
        _write(self._root / HEADS, json.dumps(heads).encode())
        if expected_head is not None:
            self._prune(expected_head, heads)

    async def drop(self, branch: str, *, expected_head: str | None) -> None:
        async with self._lock:
            await asyncio.to_thread(self._drop, branch, expected_head)

    def _drop(self, branch: str, expected_head: str | None) -> None:
        heads = self._heads()
        if heads.get(branch) != expected_head:
            raise RepositoryChangedError
        head = heads.pop(branch, None)
        if head is None:
            return
        _write(self._root / HEADS, json.dumps(heads).encode())
        self._prune(head, heads)

    def _prune(self, commit: str, heads: dict[str, str]) -> None:
        # A head's bundle holds its whole history, so one no head names is never read again.
        if commit not in heads.values():
            self._bundle_path(commit).unlink(missing_ok=True)

    def _heads(self) -> dict[str, str]:
        path = self._root / HEADS
        return json.loads(path.read_bytes()) if path.exists() else {}

    def _bundle_path(self, commit: str) -> Path:
        if not COMMIT.fullmatch(commit):
            raise NotACommitError
        return self._root / BUNDLES / f"{commit}.bundle"


def _write(path: Path, data: bytes) -> None:
    # Replaced in one step: a runtime that stops midway leaves the file as it was.
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.partial")
    partial.write_bytes(data)
    partial.replace(path)
