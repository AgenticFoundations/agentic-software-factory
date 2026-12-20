from typing import Protocol

from pydantic_ai.workspaces import WorkspaceBackend, WorkspaceRef


class SandboxWorkspace(WorkspaceBackend, Protocol):
    async def aclose(self) -> None: ...


class SandboxRunner(Protocol):
    # Built without I/O: the sandbox is found and attached on first use. `None` for a ref to
    # another kind of environment.
    def workspace(self, last_used: WorkspaceRef | None) -> SandboxWorkspace | None: ...
