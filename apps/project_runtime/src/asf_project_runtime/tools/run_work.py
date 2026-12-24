from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic_ai import ModelRetry

from asf_project_runtime.workgraph.base import Emitted, Event

RECORDED = "Recorded."
RUN_ENDED = "Recorded. Make no more tool calls; reply with one short line to finish."
ONE_RESULT = "Your run already recorded its result; reply with one short line to finish."


@dataclass
class RunWork:
    """A run's part in the work: the event it is on, if any, and the events its tools emitted.

    The emitted events count only once the run is saved.
    """

    # None in a chat run, which no event started.
    event: Event | None = None
    # The name of the agent a role or name stands for, or None for one the project doesn't
    # have; unset in a chat run, whose agents name nobody.
    resolve: Callable[[str], str | None] | None = None
    emitted: list[Emitted] = field(default_factory=list[Emitted])
    saved: bool = False
    _ended: bool = field(default=False, init=False)

    def add(self, emitted: Emitted) -> str:
        self.emitted.append(emitted)
        return RECORDED

    def hand_on(self, emitted: Emitted) -> str:
        """Adds the run's result: the one event that hands the work on and ends the run."""
        if self._ended:
            raise ModelRetry(ONE_RESULT)
        self._ended = True
        self.emitted.append(emitted)
        return RUN_ENDED
