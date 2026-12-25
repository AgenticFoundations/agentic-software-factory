import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import asdict
from uuid import uuid4

from asf_model_client import MaxTokensReachedError, ModelAnswerUnusableError
from pydantic_ai.exceptions import RunTimedOut, UsageLimitExceeded

from asf_project_runtime.agents.agent_registry import AgentRegistry, ServedAgent
from asf_project_runtime.capabilities.errors import WorkNotKeptError
from asf_project_runtime.engine.engine import RunRequest
from asf_project_runtime.loop.errors import RunFailedError
from asf_project_runtime.loop.handler import SUPERVISOR, Handler
from asf_project_runtime.run_work import RunWork
from asf_project_runtime.workgraph.base import Emitted, Event, WorkGraph
from asf_project_runtime.workgraph.board import find_task
from asf_project_runtime.workgraph.event_types import REQUIREMENTS_FINALIZED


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


RUN_TOO_LONG = "The run took too long or made too many model requests; finish in fewer steps."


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
        check: Callable[[Sequence[Emitted]], Awaitable[None]],
        last_failure: str | None,
    ) -> Sequence[Emitted]:
        run_work = RunWork(event=event, resolve=self._resolve, check=check)
        prompt = await self._prompt(event)
        if last_failure is not None:
            prompt += f"\n\nYour last attempt at this failed, so avoid it: {last_failure}"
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
        except (WorkNotKeptError, ModelAnswerUnusableError, MaxTokensReachedError) as exc:
            raise RunFailedError(exc.detail) from exc
        except (RunTimedOut, UsageLimitExceeded) as exc:
            raise RunFailedError(RUN_TOO_LONG) from exc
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
