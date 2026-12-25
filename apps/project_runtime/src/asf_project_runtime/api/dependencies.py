from collections.abc import AsyncIterator
from typing import Annotated

from asf_model_client import build_model, load_config
from fastapi import Depends
from pydantic_ai.conversation_store import ConversationStore
from pydantic_ai.models import Model
from pydantic_ai.models.concurrency import ConcurrencyLimitedModel
from pydantic_ai_harness.conversation_store import SqliteConversationStore
from pydantic_ai_harness.work_log import FileWorkLogStore

from asf_project_runtime.agents.agent_registry import AgentRegistry
from asf_project_runtime.capabilities.capability_registry import CapabilityRegistry
from asf_project_runtime.capabilities.catalog import project_capabilities
from asf_project_runtime.engine.engine import Engine
from asf_project_runtime.loop.catalog import event_catalog
from asf_project_runtime.loop.supervisor import Supervisor
from asf_project_runtime.loop.team import ProjectTeam
from asf_project_runtime.repository.files import FileRepositoryStore
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner
from asf_project_runtime.settings import (
    AgentSettings,
    ConcurrencySettings,
    DataSettings,
    SandboxServiceSettings,
    requirements_draft_timeout,
)
from asf_project_runtime.tools.catalog import project_tools
from asf_project_runtime.tools.tool_registry import ToolRegistry
from asf_project_runtime.workgraph.base import WorkGraph
from asf_project_runtime.workgraph.sqlite import SqliteWorkGraph

CONVERSATIONS_FILE = "conversations.sqlite"
EVENTS_FILE = "events.sqlite"
REPOSITORY_DIR = "repository"
WORK_LOGS_DIR = "work-logs"


def model() -> Model:
    # Missing gateway settings fail startup, so the runtime never reports healthy without them.
    limit = ConcurrencySettings.model_validate({}).max_model_requests_at_once
    return ConcurrencyLimitedModel(build_model(load_config()), limiter=limit)


ModelDep = Annotated[Model, Depends(model, scope="lifespan")]


def work_graph() -> WorkGraph:
    return SqliteWorkGraph(DataSettings.model_validate({}).data_path / EVENTS_FILE)


WorkGraphDep = Annotated[WorkGraph, Depends(work_graph, scope="lifespan")]


def tool_registry(graph: WorkGraphDep) -> ToolRegistry:
    settings_file = AgentSettings.model_validate({}).project_settings_path
    return project_tools(graph, lambda: requirements_draft_timeout(settings_file))


ToolsDep = Annotated[ToolRegistry, Depends(tool_registry, scope="lifespan")]


def capability_registry() -> CapabilityRegistry:
    # Sandbox settings are checked on first use, so the runtime still starts without a sandbox
    # service; malformed settings fail startup.
    data_path = DataSettings.model_validate({}).data_path
    return project_capabilities(
        OpenSandboxRunner(SandboxServiceSettings.model_validate({})),
        FileRepositoryStore(data_path / REPOSITORY_DIR),
        FileWorkLogStore(data_path / WORK_LOGS_DIR),
    )


CapabilitiesDep = Annotated[CapabilityRegistry, Depends(capability_registry, scope="lifespan")]


def conversation_store() -> ConversationStore:
    # A missing data path fails startup, rather than conversations being lost.
    return SqliteConversationStore(
        database=DataSettings.model_validate({}).data_path / CONVERSATIONS_FILE
    )


def engine(
    model: ModelDep,
    tools: ToolsDep,
    capabilities: CapabilitiesDep,
    store: Annotated[ConversationStore, Depends(conversation_store, scope="lifespan")],
) -> Engine:
    return Engine(model, tools, capabilities, store)


EngineDep = Annotated[Engine, Depends(engine, scope="lifespan")]


def agent_registry(engine: EngineDep) -> AgentRegistry:
    return AgentRegistry(AgentSettings.model_validate({}).agents_path, engine)


AgentRegistryDep = Annotated[AgentRegistry, Depends(agent_registry, scope="lifespan")]


async def supervisor(graph: WorkGraphDep, agents: AgentRegistryDep) -> AsyncIterator[Supervisor]:
    supervisor = Supervisor(
        graph,
        event_catalog(),
        ProjectTeam(agents, graph),
        max_runs=ConcurrencySettings.model_validate({}).max_runs_at_once,
    )
    async with supervisor.running():
        yield supervisor


SupervisorDep = Annotated[Supervisor, Depends(supervisor, scope="lifespan")]
