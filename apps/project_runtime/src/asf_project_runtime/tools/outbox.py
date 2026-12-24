from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from asf_project_runtime.workgraph.base import Emitted


@dataclass
class Outbox:
    """The events a run's tools emitted.

    They count only once the run is saved: in the work loop they are its outcome, and a chat
    run's are appended then.
    """

    emitted: list[Emitted] = field(default_factory=list[Emitted])
    saved: bool = False


class EventSink(Protocol):
    async def emit(self, emitted: Sequence[Emitted], emitted_by: str) -> object: ...
