import json
from collections.abc import Sequence
from uuid import uuid4

from asf_project_runtime.agents.agent_registry import AgentRegistry, ServedAgent
from asf_project_runtime.engine.engine import RunRequest
from asf_project_runtime.loop.handler import Handler
from asf_project_runtime.tools.outbox import Outbox
from asf_project_runtime.workgraph.base import Emitted, Event, WorkGraph

UNATTENDED = (
    "Nobody reads your replies in this run: do the work, then end it by calling the one tool "
    "that records your result."
)


class ProjectTeam:
    """The project's agents as the work loop's handlers, as the control plane last defined them."""

    def __init__(self, registry: AgentRegistry, graph: WorkGraph) -> None:
        self._registry = registry
        self._graph = graph

    def resolve(self, agent: str) -> str | None:
        agents = self._registry.list_agents()
        found = next((a for a in agents if a.definition.name == agent), None) or next(
            (a for a in agents if a.definition.agent_key == agent), None
        )
        return None if found is None else found.definition.name

    def handler(self, name: str) -> Handler | None:
        agents = self._registry.list_agents()
        found = next((a for a in agents if a.definition.name == name), None)
        return None if found is None else AgentHandler(found, self._graph)


class AgentHandler:
    def __init__(self, agent: ServedAgent, graph: WorkGraph) -> None:
        self._agent = agent
        self._graph = graph

    async def handle(self, event: Event) -> Sequence[Emitted]:
        # A new conversation for every run, kept so each run can be read back.
        outbox = Outbox()
        run = await self._agent.start_run(
            RunRequest(
                conversation_id=f"event-{event.id}-{uuid4().hex}",
                run_id=uuid4().hex,
                parent_run_id=None,
                prompt=await self._prompt(event),
                outbox=outbox,
            )
        )
        async for _ in run:
            pass
        return outbox.emitted

    async def _prompt(self, event: Event) -> str:
        lines = [f"Event {event.id} arrived for you: {event.type}, from {event.emitted_by}."]
        if event.task is not None:
            lines.append(f"Task: {event.task}.")
        lines.append(f"Details: {json.dumps(dict(event.payload))}")
        earlier = [
            e
            for e in await self._graph.find()
            if e.emitted_by == self._agent.definition.name and e.task == event.task
        ]
        if earlier:
            last = earlier[-1]
            lines.append(
                f"Your earlier result in this work: {last.type}: {json.dumps(dict(last.payload))}"
            )
        lines.append(UNATTENDED)
        return "\n\n".join(lines)
