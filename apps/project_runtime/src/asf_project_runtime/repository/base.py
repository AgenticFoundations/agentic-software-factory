import re
from typing import Protocol

# A full SHA-1 or SHA-256 commit id, as git prints it.
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


class RepositoryStore(Protocol):
    """The project's code: each branch's last saved commit, and a git bundle for each.

    It is the code's lasting copy; a sandbox holds working copies that may go at any time. Commit
    ids come from sandboxes, which the runtime doesn't trust: a store refuses any that isn't a full
    commit id.
    """

    async def head(self, branch: str) -> str | None:
        """The branch's last saved commit; None for a branch never saved."""
        ...

    async def bundle(self, commit: str) -> bytes:
        """The bundle saved with a branch's head: its whole history.

        Raises `RepositoryChangedError` once no head names the commit any more.
        """
        ...

    async def save(
        self, branch: str, commit: str, bundle: bytes, *, expected_head: str | None
    ) -> None:
        """Makes the commit the branch's head if `expected_head` still is the head.

        Raises `RepositoryChangedError` when another run moved the branch meanwhile.
        """
        ...

    async def drop(self, branch: str, *, expected_head: str | None) -> None:
        """Forgets the branch, as once its work is merged, if `expected_head` still is the head.

        Raises `RepositoryChangedError` when another run moved the branch meanwhile.
        """
        ...
