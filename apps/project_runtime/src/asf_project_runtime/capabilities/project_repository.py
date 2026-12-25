import asyncio
from collections.abc import Mapping
from dataclasses import dataclass

import structlog
from pydantic_ai.workspaces import (
    CommandResult,
    Workspace,
    WorkspaceCommand,
    WorkspaceError,
    WrapperWorkspace,
)

from asf_project_runtime.errors import ProjectRuntimeError
from asf_project_runtime.repository.base import RepositoryStore
from asf_project_runtime.repository.errors import RepositoryCommandFailedError
from asf_project_runtime.workgraph.base import Event

log = structlog.stdlib.get_logger(__name__)

MAIN = "main"
# Inside git's own folder, so never part of the work.
BUNDLE = ".git/asf.bundle"
# Room for a large history's bundle to go into the sandbox.
GIT_SECONDS = 120


@dataclass
class Branch:
    """The branch a run works on: a task's own, which starts from main, or main for all else."""

    name: str
    # Its last saved commit, `None` until a run saves one.
    parent: str | None = None
    # Where the run starts: the branch's last saved commit, or main's for a new task branch.
    start: str | None = None
    main: str | None = None

    @classmethod
    async def of(cls, event: Event | None, store: RepositoryStore) -> "Branch":
        name = f"task/{event.task}" if event is not None and event.task else MAIN
        parent = await store.head(name)
        main = parent if name == MAIN else await store.head(MAIN)
        return cls(name, parent, parent or main, main)


class RepositoryWorkspace(WrapperWorkspace):
    """The sandbox, with the run's branch checked out on first use.

    A run that never uses the sandbox never waits for it.
    """

    def __init__(self, wrapped: Workspace, event: Event | None, store: RepositoryStore) -> None:
        super().__init__(wrapped)
        # Set once checked out.
        self.branch: Branch | None = None
        self._event = event
        self._store = store
        # Tools may run at once; only the first checks out.
        self._lock = asyncio.Lock()

    async def run(
        self,
        command: WorkspaceCommand,
        *,
        shell: bool = False,
        env: Mapping[str, str] | None = None,
        timeout: float | None = None,
        cwd: str | None = None,
    ) -> CommandResult:
        await self._check_out()
        return await super().run(command, shell=shell, env=env, timeout=timeout, cwd=cwd)

    async def resolve(self, path: str, *, base: str | None = None) -> str:
        # Every file operation resolves its paths first.
        await self._check_out()
        return await super().resolve(path, base=base)

    async def save(self) -> str | None:
        """Saves the commit the run's work ended at, if it made one, and returns that commit."""
        branch = self.branch
        if branch is None:
            return None
        git = _Git(self.wrapped)
        commit = await git.head()
        if commit is not None and commit != branch.start:
            await git.run("bundle", "create", "-q", BUNDLE, "HEAD")
            bundle = await self.wrapped.read_bytes(BUNDLE)
            await self._store.save(branch.name, commit, bundle, parent=branch.parent)
        return commit

    async def _check_out(self) -> None:
        async with self._lock:
            if self.branch is not None:
                return
            branch = await Branch.of(self._event, self._store)
            try:
                await _Git(self.wrapped).check_out(self._store, branch)
            except ProjectRuntimeError as exc:
                # Told to the model as the tool's failure; the next use tries again.
                raise WorkspaceError(exc.detail) from exc
            self.branch = branch


@dataclass
class _Git:
    workspace: Workspace

    async def check_out(self, store: RepositoryStore, branch: Branch) -> None:
        await self.run("init", "-q", "-b", MAIN)
        await self.run("config", "user.name", "ASF agent")
        await self.run("config", "user.email", "agent@asf.invalid")
        if branch.start is None:
            return
        await self._fetch(store, branch.start)
        # Changes and untracked files a run left behind go; ignored ones, such as installed
        # packages, stay.
        await self.run("checkout", "-q", "-f", "-B", branch.name, branch.start)
        await self.run("clean", "-q", "-f", "-d")
        if branch.name != MAIN and branch.main is not None:
            # So a task's work can be compared with main.
            await self._fetch(store, branch.main)
            await self.run("branch", "-f", MAIN, branch.main)

    async def head(self) -> str | None:
        result = await self._git("rev-parse", "-q", "--verify", "HEAD")
        return result.stdout.strip() or None

    async def run(self, *args: str) -> None:
        result = await self._git(*args)
        if result.exit_code != 0:
            # The exit code only: git's output can quote the project's files.
            log.warning("git_failed", log_id="5c0e9a", command=args[0], exit_code=result.exit_code)
            raise RepositoryCommandFailedError

    async def _fetch(self, store: RepositoryStore, commit: str) -> None:
        # Sandboxes mostly outlive runs, so most runs find the commit already there.
        if (await self._git("cat-file", "-e", f"{commit}^{{commit}}")).exit_code != 0:
            await self.workspace.write_bytes(BUNDLE, await store.bundle(commit))
            await self.run("fetch", "-q", BUNDLE)
            await self.workspace.remove(BUNDLE)

    async def _git(self, *args: str) -> CommandResult:
        return await self.workspace.run(["git", *args], timeout=GIT_SECONDS)
