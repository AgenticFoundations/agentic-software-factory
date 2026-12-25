import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import asdict
from uuid import uuid4

from asf_model_client import MaxTokensReachedError, ModelAnswerUnusableError, PromptTooLongError
from pydantic_ai.exceptions import UsageLimitExceeded

from asf_project_runtime.agents.agent_registry import AgentRegistry, ServedAgent
from asf_project_runtime.capabilities.errors import (
    ChangedAfterApprovalError,
    WorkOffBranchError,
    WorkTooLargeError,
)
from asf_project_runtime.engine.engine import RunRequest
from asf_project_runtime.loop.handler import SUPERVISOR, AgentFaultError, Handler
from asf_project_runtime.run_work import RunWork
from asf_project_runtime.workgraph.base import Emitted, Event, WorkGraph
from asf_project_runtime.workgraph.board import find_task
from asf_project_runtime.workgraph.event_types import REQUIREMENTS_FINALIZED

EARLIER_FAILURE = "An earlier attempt at this failed, and nothing it did was kept."
# What an agent's next attempt is told of a failure it caused, in words it can act on.
TOOLS_MISUSED = (
    "It kept calling tools that don't exist, with arguments they refused, or again after they "
    "refused; call only your tools, as they describe, and do what a tool says when it refuses."
)
ADVICE: Mapping[type[Exception], str] = {
    ModelAnswerUnusableError: TOOLS_MISUSED,
    MaxTokensReachedError: (
        "A reply was cut off at its length limit; keep each reply and tool call short: write a "
        "long file in several parts, and keep each finding, summary and answer to a few sentences."
    ),
    PromptTooLongError: (
        "It outgrew the model's context window; read only the files, and the parts of them, you "
        "need, and keep the output of any command short, for example with `| tail -n 50`."
    ),
    UsageLimitExceeded: (
        "It ran out of steps before it recorded its result; do only what this event needs, and end "
        "the run with one of the tools your instructions name for it as soon as the work is done."
    ),
    WorkOffBranchError: (
        "Its commits didn't build on the commit it started from; add commits on top of it, without "
        "amending, rebasing, or resetting to or checking out another commit."
    ),
    WorkTooLargeError: (
        "Its commits were too large to keep, likely from installed packages or build output; list "
        "those in .gitignore before committing, and commit only source files."
    ),
    ChangedAfterApprovalError: (
        "It changed the approved work; complete the task on the approved commit as it is."
    ),
}


class ProjectTeam:
    """The project's agents, as the control plane last defined them."""

    def __init__(self, registry: AgentRegistry, graph: WorkGraph) -> None:
        self._registry = registry
        self._graph = graph

    def resolve(self, name_or_role: str) -> str | None:
        agents = self._registry.list_agents()
        found = next((a for a in agents if a.definition.name == name_or_role), None) or next(
            (a for a in agents if a.definition.agent_key == name_or_role), None
        )
        return None if found is None else found.definition.name

    def handler(self, name: str) -> Handler | None:
        agents = self._registry.list_agents()
        found = next((a for a in agents if a.definition.name == name), None)
        return None if found is None else AgentHandler(found, self._graph, self.resolve)


class AgentHandler:
    def __init__(
        self, agent: ServedAgent, graph: WorkGraph, resolve: Callable[[str], str | None]
    ) -> None:
        self._agent = agent
        self._graph = graph
        self._resolve = resolve

    async def handle(
        self,
        event: Event,
        *,
        check_outcome: Callable[[Sequence[Emitted]], Awaitable[None]],
        last_failure: str | None,
    ) -> Sequence[Emitted]:
        run_work = RunWork(event=event, resolve=self._resolve, check_outcome=check_outcome)
        prompt = await self._prompt(event)
        if last_failure is not None:
            prompt += f"\n\n{EARLIER_FAILURE} {last_failure}"
        try:
            run = await self._agent.start_run(
                RunRequest(
                    # A new conversation for every run, kept so each run can be read back.
                    conversation_id=f"event-{event.id}-{uuid4().hex}",
                    run_id=uuid4().hex,
                    parent_run_id=None,
                    prompt=prompt,
                    run_work=run_work,
                    attended=False,
                )
            )
            async for _ in run:
                pass
            # Again for an agent without the project's code, whose run nothing checked; a refusal
            # reaches the supervisor as it is.
            await check_outcome(run_work.emitted)
        except tuple(ADVICE) as exc:
            advice = next(text for kind, text in ADVICE.items() if isinstance(exc, kind))
            raise AgentFaultError(advice) from exc
        return run_work.emitted

    async def _prompt(self, event: Event) -> str:
        lines = [f"Event {event.id} arrived for you: {event.type}, from {event.emitted_by}."]
        if event.task is not None:
            task = await find_task(self._graph, event.task)
            details = "" if task is None else f" {json.dumps(asdict(task))}"
            lines.append(f"Task {event.task}:{details}")
        lines.append(f"Details: {json.dumps(dict(event.payload))}")
        if (earlier := await self._earlier_result(event)) is not None:
            details = json.dumps(dict(earlier.payload))
            lines.append(f"Your earlier result in this work: {earlier.type}: {details}")
        return "\n\n".join(lines)

    async def _earlier_result(self, event: Event) -> Event | None:
        events = await self._graph.find()
        # Work without a task counts from the requirements last finalized, this event included:
        # what came before belongs to earlier work.
        start = 0
        if event.task is None:
            finals = [e.id for e in events if e.type == REQUIREMENTS_FINALIZED and e.id <= event.id]
            start = max(finals, default=0)
        mine = [
            e
            for e in events
            if start < e.id < event.id
            and e.emitted_by == self._agent.definition.name
            and e.task == event.task
            # A result hands the work on to another agent; records and drafts don't.
            and e.handler not in {None, SUPERVISOR}
        ]
        return mine[-1] if mine else None
