from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from pydantic import JsonValue
from pydantic_ai import ModelRetry

from asf_project_runtime.workgraph.base import SUPERVISOR, Emitted, Event
from asf_project_runtime.workgraph.event_types import (
    ESCALATION_ANSWERED,
    ESCALATION_DEFERRED,
    ESCALATION_RAISED,
)

# Asking again could fail the same way without end.
ESCALATION_ADVICE = (
    "Don't ask anyone again in this run: decide from what you know, say in your result what "
    "you assumed, and end the run as your instructions say for the event you asked on "
    "(`asked_on` in the details)."
)

RECORDED = "Recorded."
RUN_ENDED = "Recorded. Make no more tool calls; reply with one short line to finish."
ONE_RESULT = "Your run already recorded its result; reply with one short line to finish."
# An escalation's asker waits for this run's reply.
ANSWER_FIRST = (
    "Your run is on an escalation: end it with `answer_escalation`, from what you know, and say "
    "in your answer who can settle what you can't. If your design or plan must change first, "
    "end it with `reopen_design` or `reopen_plan`, whichever you have."
)
OR_ASK_FIRST = " To ask someone else first, end it with `raise_escalation`, if you have it."
RELAY_DEFERRAL = (
    "Your run is on a deferral of a question you passed on: pass it on to the one who asked you, "
    "with `reopen_plan` or `reopen_design`, whichever you have, and the deferral's reason."
)
ESCALATION_RESULTS = {ESCALATION_ANSWERED, ESCALATION_RAISED}

# How a task's approved commit stands against its working copy and main.
MergeCheck = Literal["mergeable", "changed_after_approval", "behind_main"]


@dataclass(frozen=True)
class Work:
    """The event a run's work is on."""

    type: str
    task: str | None
    payload: Mapping[str, JsonValue]
    id: int

    def reply(self) -> dict[str, JsonValue]:
        return {"reply_to": self.id, "asked_on": self.payload.get("asked_on")}


def work_of(event: Event) -> Work:
    """The event itself, or for a reply to an escalation, the event it was asked on."""
    asked_on = event.payload.get("asked_on")
    if event.type in {ESCALATION_ANSWERED, ESCALATION_DEFERRED} and isinstance(asked_on, dict):
        type_, payload, id_ = asked_on.get("type"), asked_on.get("payload"), asked_on.get("id")
        if isinstance(type_, str) and isinstance(payload, dict) and isinstance(id_, int):
            return Work(type_, event.task, payload, id_)
    return Work(event.type, event.task, event.payload, event.id)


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
    # Set in the work loop: refuses an outcome the loop won't accept, so it must run before any of
    # the run's work is kept.
    check_outcome: Callable[[Sequence[Emitted]], Awaitable[None]] | None = None
    # Set when the run has the project's code.
    check_merge: Callable[[str], Awaitable[MergeCheck]] | None = None
    to_merge: str | None = None
    saved: bool = False
    _ended: bool = field(default=False, init=False)

    @property
    def ended(self) -> bool:
        return self._ended

    @property
    def work(self) -> Work | None:
        return None if self.event is None else work_of(self.event)

    @property
    def on_escalation(self) -> bool:
        work = self.work
        return work is not None and work.type == ESCALATION_RAISED

    @property
    def passed_on(self) -> bool:
        """Whether the run's question was passed on already: to this agent, or by it earlier."""
        work, event = self.work, self.event
        if work is None or event is None or not self.on_escalation:
            return False
        asked_on = work.payload.get("asked_on")
        to_it = isinstance(asked_on, dict) and asked_on.get("type") == ESCALATION_RAISED
        return to_it or event.type != ESCALATION_RAISED

    @property
    def nobody_answered(self) -> bool:
        # The supervisor answers an escalation only when nobody could.
        event = self.event
        return (
            event is not None
            and event.type == ESCALATION_ANSWERED
            and event.emitted_by == SUPERVISOR
        )

    @property
    def on_deferral(self) -> bool:
        return self.event is not None and self.event.type == ESCALATION_DEFERRED

    def add(self, emitted: Emitted) -> str:
        self.emitted.append(emitted)
        return RECORDED

    def hand_on(
        self, emitted: Emitted, *, to_merge: str | None = None, deferral: Emitted | None = None
    ) -> str:
        """Adds the run's result: the one event that hands the work on and ends the run.

        `to_merge` is a task's approved commit, which main moves to once the run is saved. A
        `deferral` replies to the escalation the run is on, and goes with the deferrer's own
        reopened work as the result.
        """
        if self._ended:
            raise ModelRetry(ONE_RESULT)
        if self.on_escalation and deferral is None and emitted.type not in ESCALATION_RESULTS:
            if self.on_deferral:
                raise ModelRetry(RELAY_DEFERRAL)
            raise ModelRetry(ANSWER_FIRST + ("" if self.passed_on else OR_ASK_FIRST))
        self._ended = True
        self.to_merge = to_merge
        self.emitted += [emitted] if deferral is None else [deferral, emitted]
        return RUN_ENDED

    def stamp_commit(self, commit: str) -> None:
        self.emitted = [replace(e, payload={**e.payload, "commit": commit}) for e in self.emitted]
