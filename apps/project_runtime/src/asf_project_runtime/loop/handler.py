from collections.abc import Awaitable, Callable, Sequence
from typing import Protocol

from asf_project_runtime.workgraph.base import Emitted, Event

SUPERVISOR = "supervisor"


class Handler(Protocol):
    async def handle(
        self,
        event: Event,
        *,
        check: Callable[[Sequence[Emitted]], Awaitable[None]],
        last_failure: str | None,
    ) -> Sequence[Emitted]:
        """What it emits ends the run, all or nothing.

        `check` refuses an outcome the loop won't accept, before the run keeps any work.
        `last_failure` is why the run's last attempt failed, if it did. Raises `RunFailedError`
        when the run failed for something its agent did.
        """
        ...


class Team(Protocol):
    """The project's agents, as the work loop's handlers."""

    def resolve(self, name_or_role: str) -> str | None:
        """The name of the agent with this name, or else of the first with this role."""
        ...

    def handler(self, name: str) -> Handler | None: ...
