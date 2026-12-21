from functools import partial
from pathlib import Path
from typing import Annotated

from asf_model_client import build_model, load_config
from fastapi import Depends
from pydantic_ai.conversation_store import ConversationStore
from pydantic_ai.models import Model
from pydantic_ai_harness.conversation_store import SqliteConversationStore

from asf_project_runtime.agents.service import AgentBuilder, build_agent
from asf_project_runtime.capabilities.capability_registry import CapabilityRegistry
from asf_project_runtime.capabilities.catalog import project_capabilities
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner
from asf_project_runtime.settings import AgentSettings, ChatSettings, SandboxServiceSettings
from asf_project_runtime.tools.catalog import project_tools
from asf_project_runtime.tools.tool_registry import ToolRegistry

CONVERSATIONS_FILE = "conversations.sqlite"


def model() -> Model:
    # Missing gateway settings fail startup, so the runtime never reports healthy without them.
    return build_model(load_config())


ModelDep = Annotated[Model, Depends(model, scope="lifespan")]


def tool_registry() -> ToolRegistry:
    return project_tools()


ToolsDep = Annotated[ToolRegistry, Depends(tool_registry, scope="lifespan")]


def capability_registry() -> CapabilityRegistry:
    # Sandbox settings are checked on first use, so the runtime still starts without a sandbox
    # service; malformed settings fail startup.
    return project_capabilities(OpenSandboxRunner(SandboxServiceSettings.model_validate({})))


CapabilitiesDep = Annotated[CapabilityRegistry, Depends(capability_registry, scope="lifespan")]


def agent_builder(model: ModelDep, tools: ToolsDep, capabilities: CapabilitiesDep) -> AgentBuilder:
    return partial(build_agent, model, tools, capabilities)


AgentBuilderDep = Annotated[AgentBuilder, Depends(agent_builder, scope="lifespan")]


def agents_path() -> Path | None:
    return AgentSettings.model_validate({}).agents_path


AgentsPathDep = Annotated[Path | None, Depends(agents_path, scope="lifespan")]


def conversation_store() -> ConversationStore:
    # A missing data path fails startup, rather than conversations being lost.
    return SqliteConversationStore(
        database=ChatSettings.model_validate({}).data_path / CONVERSATIONS_FILE
    )


ConversationStoreDep = Annotated[ConversationStore, Depends(conversation_store, scope="lifespan")]
