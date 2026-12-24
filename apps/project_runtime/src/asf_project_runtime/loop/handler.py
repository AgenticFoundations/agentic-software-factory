from collections.abc import Sequence
from typing import Protocol

from asf_project_runtime.workgraph.base import Emitted, Event


class Handler(Protocol):
    async def handle(self, event: Event) -> Sequence[Emitted]:
        """What it emits ends the run, all or nothing."""
        ...


class Team(Protocol):
    """The project's agents, as the work loop's handlers."""

    def resolve(self, agent: str) -> str | None:
        """The name of the agent with this name, or else of the first with this role."""
        ...

    def handler(self, name: str) -> Handler | None:
        """The handler of the agent with this name."""
        ...
