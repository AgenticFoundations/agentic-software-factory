from collections.abc import AsyncGenerator
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import structlog
from asf_contracts.agents import PublishedAgent, load_agents
from pydantic_ai.conversation_store import ConversationEntry
from pydantic_ai.ui import NativeEvent

from asf_project_runtime.agents.errors import AgentNotFoundError
from asf_project_runtime.engine.engine import Engine, RunRequest

log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True)
class ServedAgent:
    """One of the project's agents, as its definition stood when the registry handed it out."""

    definition: PublishedAgent
    engine: Engine

    async def start_run(self, request: RunRequest) -> AsyncGenerator[NativeEvent]:
        return await self.engine.start_run(self.definition, request)

    async def history(self, conversation_id: str) -> list[ConversationEntry]:
        return await self.engine.history(self.definition, conversation_id)


class AgentRegistry:
    """The project's agents, as the control plane currently defines them."""

    def __init__(self, definitions: Path | None, engine: Engine) -> None:
        # Unset outside a project (locally), which then has no agents.
        self._definitions = definitions
        self._engine = engine
        # The content last handled, as its hash: parsed again only when it changes.
        self._digest: str | None = None
        self._agents: list[ServedAgent] = []

    def list_agents(self) -> list[ServedAgent]:
        # The control plane adds and removes agents by rewriting the file, so it is checked on
        # every call and read again when its content changed.
        if self._definitions is None:
            return []
        content = self._definitions.read_bytes()
        digest = sha256(content).hexdigest()
        if digest == self._digest:
            return self._agents
        try:
            definitions, refused = load_agents(content.decode())
        except (ValueError, TypeError):
            # Definitions this harness can't read leave the agents as they were; with none read
            # yet, there is nothing to serve.
            if self._digest is None:
                raise
            self._digest = digest
            log.exception("agents_unusable", log_id="7e2b94", digest=digest)
            return self._agents
        for definition in refused:
            log.warning(
                "agent_refused",
                log_id="d41f8a",
                agent_id=definition.id,
                unknown=definition.unknown,
            )
        # Requests read this from several threads: the agents go first, so the digest never
        # names agents not yet in place.
        self._agents = [ServedAgent(definition, self._engine) for definition in definitions]
        self._digest = digest
        return self._agents

    def get_agent(self, agent_id: UUID) -> ServedAgent:
        agent = next((a for a in self.list_agents() if a.definition.id == agent_id), None)
        if agent is None:
            raise AgentNotFoundError
        return agent
