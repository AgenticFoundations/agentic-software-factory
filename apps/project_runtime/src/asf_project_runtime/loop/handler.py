from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from pydantic import JsonValue

from asf_project_runtime.workgraph.base import Event


@dataclass(frozen=True)
class Emitted:
    type: str
    task: str | None = None
    payload: Mapping[str, JsonValue] = field(default_factory=dict[str, JsonValue])
    not_before: datetime | None = None


class Handler(Protocol):
    async def handle(self, event: Event) -> Sequence[Emitted]:
        """Handles one event; what it emits ends the run, all or nothing."""
        ...
