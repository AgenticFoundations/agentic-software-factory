import sqlite3
from pathlib import Path
from typing import Annotated

from asf_model_client import build_model, load_config
from fastapi import Depends
from pydantic_ai.conversation_store import ConversationStore
from pydantic_ai.models import Model
from pydantic_ai_harness.conversation_store import SqliteConversationStore

from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner
from asf_project_runtime.settings import AgentSettings, ChatSettings, SandboxServiceSettings
from asf_project_runtime.tools import ToolRegistry

CONVERSATIONS_FILE = "conversations.sqlite"


def model() -> Model:
    # Missing gateway settings fail startup, so the runtime never reports healthy without them.
    return build_model(load_config())


ModelDep = Annotated[Model, Depends(model, scope="lifespan")]


def tool_registry() -> ToolRegistry:
    # Sandbox settings are checked on first use, so the runtime still starts without a sandbox
    # service; malformed settings fail startup.
    return ToolRegistry(sandboxes=OpenSandboxRunner(SandboxServiceSettings.model_validate({})))


ToolsDep = Annotated[ToolRegistry, Depends(tool_registry, scope="lifespan")]


def agents_path() -> Path | None:
    return AgentSettings.model_validate({}).agents_path


AgentsPathDep = Annotated[Path | None, Depends(agents_path, scope="lifespan")]


def conversation_store() -> ConversationStore:
    data_path = ChatSettings.model_validate({}).data_path
    if data_path is None:
        # One connection for the process: an in-memory database lives as long as its connection.
        return SqliteConversationStore(
            connection=sqlite3.connect(":memory:", check_same_thread=False)
        )
    data_path.mkdir(parents=True, exist_ok=True)
    return SqliteConversationStore(database=data_path / CONVERSATIONS_FILE)


ConversationStoreDep = Annotated[ConversationStore, Depends(conversation_store, scope="lifespan")]
