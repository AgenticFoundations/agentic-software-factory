import asyncio
import posixpath
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass
from uuid import uuid4

import structlog
from pydantic_ai.workspaces import (
    CommandResult,
    Workspace,
    WorkspaceCommand,
    WorkspaceError,
    WrapperWorkspace,
)

from asf_project_runtime.capabilities.errors import (
    GitFailedError,
    WorkOffBranchError,
    WorkTooLargeError,
)
from asf_project_runtime.errors import ProjectRuntimeError
from asf_project_runtime.repository.base import COMMIT, RepositoryStore
from asf_project_runtime.sandboxes.base import SandboxWorkspace
from asf_project_runtime.workgraph.base import Event

log = structlog.stdlib.get_logger(__name__)

MAIN = "main"
GIT_SECONDS = 120
# Bundles pass through the runtime's memory whole; past this, the run committed what git
# shouldn't hold, such as installed packages.
MAX_BUNDLE_BYTES = 100 * 1024 * 1024


@dataclass(frozen=True)
class Branch:
    """The branch a run works on: a task's own, which starts from main, or main for all else."""

    name: str
    head: str | None
    main: str | None

    @property
    def start(self) -> str | None:
        return self.head or self.main

    @classmethod
    async def for_run(cls, event: Event | None, store: RepositoryStore) -> "Branch":
        name = f"task/{event.task}" if event is not None and event.task else MAIN
        head = await store.head(name)
        return cls(name, head, head if name == MAIN else await store.head(MAIN))


class RepositoryWorkspace(WrapperWorkspace):
    """The run's own working copy of its branch in the sandbox, made on first use.

    Runs can share a sandbox, so each works in its own folder, a git worktree of the sandbox's one
    store of commits. A run that never uses the sandbox never waits for it.
    """

    def __init__(
        self, sandbox: SandboxWorkspace, event: Event | None, store: RepositoryStore
    ) -> None:
        super().__init__(Workspace(sandbox))
        self.checked_out: Branch | None = None
        self._sandbox = sandbox
        self._event = event
        self._store = store
        self._name = uuid4().hex
        # Tools may run at once; only the first checks out.
        self._lock = asyncio.Lock()

    async def working_dir(self) -> str:
        return posixpath.join(await self.wrapped.working_dir(), "runs", self._name)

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
        directory = cwd or await self.working_dir()
        return await super().run(command, shell=shell, env=env, timeout=timeout, cwd=directory)

    async def resolve(self, path: str, *, base: str | None = None) -> str:
        # Every file operation resolves its paths first.
        await self._check_out()
        return await super().resolve(path, base=base)

    async def save(self) -> str | None:
        """The commit the run's work ended at, saved as its branch's head when the run made it.

        None if the run never checked out, or the branch has no commit yet.
        """
        branch = self.checked_out
        if branch is None:
            return None
        git = await self._git()
        commit = await git.head()
        if await git.has_uncommitted_changes():
            log.warning("work_left_uncommitted", log_id="d41f7a", branch=branch.name)
        if commit is None or commit == branch.start:
            return commit
        if branch.start is not None and not await git.builds_on(branch.start):
            raise WorkOffBranchError
        bundle = f"{git.directory}.bundle"
        await git.check("-C", git.directory, "bundle", "create", "-q", bundle, "HEAD")
        if ((await self.wrapped.stat(bundle)).size or 0) > MAX_BUNDLE_BYTES:
            raise WorkTooLargeError
        data = await self.wrapped.read_bytes(bundle)
        await self._store.save(branch.name, commit, data, expected_head=branch.head)
        return commit

    async def aclose(self) -> None:
        try:
            if self.checked_out is not None:
                git = await self._git()
                # A sandbox gone by now took the folder with it.
                with suppress(WorkspaceError):
                    await git.remove_working_copy()
        finally:
            await self._sandbox.aclose()

    async def _check_out(self) -> None:
        async with self._lock:
            if self.checked_out is not None:
                return
            branch = await Branch.for_run(self._event, self._store)
            try:
                await (await self._git()).check_out(self._store, branch)
            except ProjectRuntimeError as exc:
                # Told to the model as the tool's failure; the next use tries again.
                raise WorkspaceError(exc.detail) from exc
            self.checked_out = branch

    async def _git(self) -> "_Git":
        root = await self.wrapped.working_dir()
        return _Git(self.wrapped, posixpath.join(root, "repo.git"), await self.working_dir())


@dataclass
class _Git:
    workspace: Workspace
    # The sandbox's store of commits, which every run's working copy shares.
    store: str
    directory: str

    async def check_out(self, store: RepositoryStore, branch: Branch) -> None:
        await self.workspace.make_dir(posixpath.dirname(self.directory))
        await self.check("init", "-q", "--bare", self.store)
        if branch.start is None:
            await self.check("init", "-q", "-b", MAIN, self.directory)
        else:
            await self._fetch(store, branch.start)
            # Detached: two runs can work on the same branch, each in its own copy.
            await self._in_store("worktree", "add", "-q", "--detach", self.directory, branch.start)
            if branch.name != MAIN and branch.main is not None:
                # So a task's work can be compared with main.
                await self._fetch(store, branch.main)
                await self._in_store("update-ref", f"refs/heads/{MAIN}", branch.main)
        await self.check("-C", self.directory, "config", "user.name", "ASF agent")
        await self.check("-C", self.directory, "config", "user.email", "agent@asf.invalid")
        # A pager would wait for a terminal the agent doesn't have.
        await self.check("-C", self.directory, "config", "core.pager", "cat")
        exclude = await self.run(
            "-C",
            self.directory,
            "rev-parse",
            "--path-format=absolute",
            "--git-path",
            "info/exclude",
        )
        # The shell tool keeps its logs in the working copy; they aren't the project's.
        await self.workspace.write_bytes(exclude.stdout.strip(), b".pydantic-ai-harness/\n")

    async def head(self) -> str | None:
        result = await self.run("-C", self.directory, "rev-parse", "-q", "--verify", "HEAD")
        commit = result.stdout.strip()
        if not commit:
            return None
        if not COMMIT.fullmatch(commit):
            raise GitFailedError
        return commit

    async def has_uncommitted_changes(self) -> bool:
        status = await self.run("-C", self.directory, "status", "--porcelain", "-uno")
        return bool(status.stdout.strip())

    async def builds_on(self, commit: str) -> bool:
        ancestor = await self.run(
            "-C", self.directory, "merge-base", "--is-ancestor", commit, "HEAD"
        )
        return ancestor.exit_code == 0

    async def remove_working_copy(self) -> None:
        await self.workspace.run(["rm", "-rf", self.directory, f"{self.directory}.bundle"])
        await self.run("-C", self.store, "worktree", "prune")

    async def check(self, *args: str) -> None:
        result = await self.run(*args)
        if result.exit_code != 0:
            # The exit code only: git's output can quote the project's files.
            log.warning("git_failed", log_id="5c0e9a", exit_code=result.exit_code)
            raise GitFailedError

    async def run(self, *args: str) -> CommandResult:
        return await self.workspace.run(["git", *args], timeout=GIT_SECONDS)

    async def _in_store(self, *args: str) -> None:
        await self.check("-C", self.store, *args)

    async def _fetch(self, store: RepositoryStore, commit: str) -> None:
        # Sandboxes mostly outlive runs, so most runs find the commit already there.
        found = await self.run("-C", self.store, "cat-file", "-e", f"{commit}^{{commit}}")
        if found.exit_code != 0:
            bundle = f"{self.directory}.bundle"
            await self.workspace.write_bytes(bundle, await store.bundle(commit))
            await self._in_store("fetch", "-q", bundle)
