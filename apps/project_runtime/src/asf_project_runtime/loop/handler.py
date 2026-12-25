from collections.abc import Awaitable, Callable, Sequence
from typing import Protocol

from asf_project_runtime.workgraph.base import Emitted, Event

SUPERVISOR = "supervisor"


class AgentFaultError(Exception):
    """A run that failed for something its agent did, which another attempt may avoid."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class Handler(Protocol):
    async def handle(
        self,
        event: Event,
        *,
        check_outcome: Callable[[Sequence[Emitted]], Awaitable[None]],
        last_failure: str | None,
    ) -> Sequence[Emitted]:
        """What it emits ends the run, all or nothing.

        `check_outcome` refuses an outcome the loop won't accept, before the run keeps any work.
        `last_failure` is why an earlier run on this event failed for its agent, if one did. A
        failure its agent caused is raised with the reason its next attempt is told.
        """
        ...


class Team(Protocol):
    """The project's agents, as the work loop's handlers."""

    def resolve(self, name_or_role: str) -> str | None:
        """The name of the agent with this name, or else of the first with this role."""
        ...

    def handler(self, name: str) -> Handler | None: ...
