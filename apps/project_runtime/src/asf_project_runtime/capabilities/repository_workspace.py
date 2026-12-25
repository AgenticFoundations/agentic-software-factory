import asyncio
import posixpath
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass
from uuid import uuid4

import anyio
import structlog
from pydantic_ai.workspaces import (
    CommandResult,
    Workspace,
    WorkspaceCommand,
    WorkspaceError,
    WrapperWorkspace,
)

from asf_project_runtime.capabilities.errors import (
    ChangedAfterApprovalError,
    GitFailedError,
    WorkOffBranchError,
    WorkTooLargeError,
)
from asf_project_runtime.errors import ProjectRuntimeError
from asf_project_runtime.repository.base import COMMIT, RepositoryStore
from asf_project_runtime.run_work import MergeCheck
from asf_project_runtime.sandboxes.base import SandboxWorkspace
from asf_project_runtime.workgraph.base import Event

log = structlog.stdlib.get_logger(__name__)

MAIN = "main"
# Where a working copy finds main, so a task's work can be compared with it. A remote ref, so no
# run's commits move it, as they could a branch every working copy shares.
MAIN_REF = "refs/remotes/origin/main"
COMMAND_SECONDS = 120
# Removing a working copy stays under the pod's 30 s shutdown grace.
CLOSE_SECONDS = 20
# Saving holds a bundle in the runtime's memory about twice over, and a chat and a loop run can
# save at once; past this, the run committed what git shouldn't hold, such as installed packages.
MAX_BUNDLE_BYTES = 50 * 1024 * 1024


@dataclass(frozen=True)
class Branch:
    """The branch a run works on: a task's own, which starts from main, or main for all else."""

    name: str
    head: str | None
    main_head: str | None

    @property
    def start(self) -> str | None:
        return self.head or self.main_head

    @classmethod
    async def for_run(cls, event: Event | None, repository: RepositoryStore) -> "Branch":
        name = f"task/{event.task}" if event is not None and event.task else MAIN
        head = await repository.head(name)
        return cls(name, head, head if name == MAIN else await repository.head(MAIN))


class RepositoryWorkspace(WrapperWorkspace):
    """The run's own working copy of its branch in the sandbox, made on first use.

    Runs can share a sandbox, so each works in its own folder, a git worktree of the sandbox's
    shared repository. A run that never uses the sandbox never waits for it.
    """

    def __init__(
        self, sandbox: SandboxWorkspace, event: Event | None, repository: RepositoryStore
    ) -> None:
        super().__init__(Workspace(sandbox))
        self.checked_out: Branch | None = None
        self._sandbox = sandbox
        self._event = event
        self._repository = repository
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

    async def reachable(self) -> bool:
        try:
            # Asks the sandbox directly: this working copy's own methods would check the code out
            # first.
            await self.wrapped.exists(".")
        except WorkspaceError:
            return False
        return True

    async def has_uncommitted_work(self) -> bool:
        if self.checked_out is None:
            return False
        return await (await self._git()).has_uncommitted_work()

    async def save(self) -> str | None:
        """Saves the run's new commit as its branch's head.

        Returns the commit the run ended at, saved or not; None when it never checked out or the
        branch has no commit.
        """
        branch = self.checked_out
        if branch is None:
            return None
        git = await self._git()
        commit = await git.head()
        if commit is None or commit == branch.start:
            return commit
        if branch.start is not None and not await git.builds_on(branch.start):
            raise WorkOffBranchError
        await self._repository.save(
            branch.name, commit, await self._bundle(git), expected_head=branch.head
        )
        return commit

    async def check_merge(self, approved: str) -> MergeCheck:
        """Whether main can move to the approved commit as it is."""
        await self._check_out()
        branch = self.checked_out
        git = await self._git()
        if branch is None or await git.head() != approved:
            return "changed_after_approval"
        if branch.main_head is not None and not await git.builds_on(branch.main_head):
            return "behind_main"
        return "mergeable"

    async def save_merge(self, approved: str) -> str:
        """Moves main to the approved commit and drops the task's branch."""
        branch = self.checked_out
        git = await self._git()
        if branch is None or await git.head() != approved:
            raise ChangedAfterApprovalError
        await self._repository.save(
            MAIN, approved, await self._bundle(git), expected_head=branch.main_head
        )
        await self._repository.drop(branch.name, expected_head=branch.head)
        return approved

    async def aclose(self) -> None:
        try:
            if self.checked_out is not None:
                with anyio.move_on_after(CLOSE_SECONDS):
                    await self._remove_working_copy()
        finally:
            await self._sandbox.aclose()

    async def _check_out(self) -> None:
        async with self._lock:
            if self.checked_out is not None:
                return
            branch = await Branch.for_run(self._event, self._repository)
            try:
                await (await self._git()).check_out(self._repository, branch)
            except (ProjectRuntimeError, WorkspaceError) as exc:
                # Told to the model as the tool's failure; the next use tries again, in a clean
                # folder.
                await self._remove_working_copy()
                detail = exc.detail if isinstance(exc, ProjectRuntimeError) else str(exc)
                raise WorkspaceError(detail) from exc
            self.checked_out = branch

    async def _bundle(self, git: "_Git") -> bytes:
        bundle = f"{git.directory}.bundle"
        await git.run(git.directory, "bundle", "create", "-q", bundle, "HEAD")
        if ((await self.wrapped.stat(bundle)).size or 0) > MAX_BUNDLE_BYTES:
            raise WorkTooLargeError
        return await self.wrapped.read_bytes(bundle)

    async def _remove_working_copy(self) -> None:
        # A sandbox gone by now took the folder with it.
        with suppress(WorkspaceError):
            await (await self._git()).remove_working_copy()

    async def _git(self) -> "_Git":
        root = await self.wrapped.working_dir()
        return _Git(self.wrapped, posixpath.join(root, "repo.git"), await self.working_dir())


@dataclass
class _Git:
    workspace: Workspace
    # The bare repository whose commits every run's working copy shares.
    bare: str
    directory: str

    async def check_out(self, repository: RepositoryStore, branch: Branch) -> None:
        runs = posixpath.dirname(self.directory)
        await self.workspace.make_dir(runs)
        await self.run(runs, "init", "-q", "--bare", self.bare)
        await self._configure(self.bare)
        if branch.start is None:
            await self.run(runs, "init", "-q", "-b", MAIN, self.directory)
            await self._configure(self.directory)
        else:
            await self._fetch(repository, branch.start)
            # Detached: two runs can work on the same branch, each in its own copy.
            await self.run(
                self.bare, "worktree", "add", "-q", "--detach", self.directory, branch.start
            )
        if branch.main_head is not None:
            await self._fetch(repository, branch.main_head)
            await self.run(self.bare, "update-ref", MAIN_REF, branch.main_head)

    async def head(self) -> str | None:
        result = await self.probe(self.directory, "rev-parse", "-q", "--verify", "HEAD")
        commit = result.stdout.strip()
        if not commit:
            return None
        if not COMMIT.fullmatch(commit):
            raise GitFailedError
        return commit

    async def has_uncommitted_work(self) -> bool:
        status = await self.probe(self.directory, "status", "--porcelain")
        return bool(status.stdout.strip())

    async def builds_on(self, commit: str) -> bool:
        ancestor = await self.probe(self.directory, "merge-base", "--is-ancestor", commit, "HEAD")
        return ancestor.exit_code == 0

    async def remove_working_copy(self) -> None:
        await self.workspace.run(
            ["rm", "-rf", self.directory, f"{self.directory}.bundle"], timeout=COMMAND_SECONDS
        )
        await self.probe(self.bare, "worktree", "prune")

    async def run(self, where: str, *args: str) -> None:
        result = await self.probe(where, *args)
        if result.exit_code != 0:
            # The exit code only: git's output can quote the project's files.
            log.warning("git_failed", log_id="5c0e9a", exit_code=result.exit_code)
            raise GitFailedError

    async def probe(self, where: str, *args: str) -> CommandResult:
        # Hooks are the project's code: the runtime's own git commands never run them.
        argv = ["git", "-c", "core.hooksPath=/dev/null", "-C", where, *args]
        return await self.workspace.run(argv, timeout=COMMAND_SECONDS)

    async def _configure(self, repository: str) -> None:
        await self.run(repository, "config", "user.name", "ASF agent")
        await self.run(repository, "config", "user.email", "agent@asf.invalid")

    async def _fetch(self, repository: RepositoryStore, commit: str) -> None:
        # Sandboxes mostly outlive runs, so most runs find the commit already there.
        found = await self.probe(self.bare, "cat-file", "-e", f"{commit}^{{commit}}")
        if found.exit_code != 0:
            bundle = f"{self.directory}.bundle"
            await self.workspace.write_bytes(bundle, await repository.bundle(commit))
            await self.run(self.bare, "fetch", "-q", bundle)
