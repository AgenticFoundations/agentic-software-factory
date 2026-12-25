from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from pydantic import JsonValue
from pydantic_ai import ModelRetry

from asf_project_runtime.workgraph.base import Emitted, Event
from asf_project_runtime.workgraph.event_types import ESCALATION_ANSWERED, ESCALATION_RAISED

RECORDED = "Recorded."
RUN_ENDED = "Recorded. Make no more tool calls; reply with one short line to finish."
ONE_RESULT = "Your run already recorded its result; reply with one short line to finish."
# Its asker waits for this run's answer, which any other result would never bring.
ANSWER_FIRST = (
    "Your run is on an escalation: end it with `answer_escalation`, from what you know, and say "
    "in your answer who can settle what you can't."
)

# How a task's approved commit stands against its working copy and main.
MergeCheck = Literal["mergeable", "changed_after_approval", "behind_main"]


@dataclass(frozen=True)
class Work:
    """The event a run's work is on."""

    type: str
    task: str | None
    payload: Mapping[str, JsonValue]


def work_of(event: Event) -> Work:
    """The event itself, or for an answer to an escalation, the event it was asked on."""
    asked_on = event.payload.get("asked_on")
    if event.type == ESCALATION_ANSWERED and isinstance(asked_on, dict):
        type_, payload = asked_on.get("type"), asked_on.get("payload")
        if isinstance(type_, str) and isinstance(payload, dict):
            return Work(type_, event.task, payload)
    return Work(event.type, event.task, event.payload)


@dataclass
class RunWork:
    """A run's part in the work: its event, the events its tools emitted, and main's next commit.

    The emitted events, and the commit main moves to with them, count only once the run is saved.
    """

    # None in a chat run, which no event started.
    event: Event | None = None
    # The name of the agent a role or name stands for, or None for one the project doesn't
    # have; unset in a chat run, as no chat agent escalates.
    resolve: Callable[[str], str | None] | None = None
    emitted: list[Emitted] = field(default_factory=list[Emitted])
    # Set in the work loop: refuses an outcome the loop won't accept.
    check: Callable[[Sequence[Emitted]], Awaitable[None]] | None = None
    # Set when the run has the project's code.
    check_merge: Callable[[str], Awaitable[MergeCheck]] | None = None
    to_merge: str | None = None
    saved: bool = False
    _ended: bool = field(default=False, init=False)

    @property
    def work(self) -> Work | None:
        return None if self.event is None else work_of(self.event)

    async def accept(self) -> None:
        """Refuses the run's outcome, before any of its work is kept, if the loop won't take it."""
        if self.check is not None:
            await self.check(self.emitted)

    def add(self, emitted: Emitted) -> str:
        self.emitted.append(emitted)
        return RECORDED

    def hand_on(self, emitted: Emitted, *, to_merge: str | None = None) -> str:
        """Adds the run's result: the one event that hands the work on and ends the run.

        `to_merge` is a task's approved commit, which main moves to once the run is saved.
        """
        if self._ended:
            raise ModelRetry(ONE_RESULT)
        on_escalation = self.event is not None and self.event.type == ESCALATION_RAISED
        if on_escalation and emitted.type != ESCALATION_ANSWERED:
            raise ModelRetry(ANSWER_FIRST)
        self._ended = True
        self.to_merge = to_merge
        self.emitted.append(emitted)
        return RUN_ENDED

    def stamp_commit(self, commit: str) -> None:
        self.emitted = [replace(e, payload={**e.payload, "commit": commit}) for e in self.emitted]
