from typing import Protocol


class RepositoryStore(Protocol):
    """The project's code: a git bundle per saved commit, and each branch's last saved commit.

    It is the code's lasting copy; a sandbox holds a working copy that may go at any time.
    """

    async def head(self, branch: str) -> str | None: ...

    async def bundle(self, commit: str) -> bytes:
        """The bundle saved with the commit: its history up to the commit."""
        ...

    async def save(self, branch: str, commit: str, bundle: bytes, *, parent: str | None) -> None:
        """Makes the commit the branch's head if `parent`, or `None` for a new branch, still is.

        Raises `RepositoryChangedError` when another run moved the branch meanwhile.
        """
        ...
