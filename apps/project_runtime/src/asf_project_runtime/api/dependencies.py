"""Everything requests share, each built once at startup; the only place that picks implementations.

Each is a lifespan dependency: FastAPI builds it before serving, so bad configuration fails
startup, and tests replace it through `app.dependency_overrides` before starting the app.
"""

from pathlib import Path
from typing import Annotated

from asf_model_client import build_model, load_config
from fastapi import Depends
from pydantic_ai.models import Model

from asf_project_runtime.sandboxes.base import SandboxRunner
from asf_project_runtime.sandboxes.opensandbox import OpenSandboxRunner
from asf_project_runtime.settings import AgentSettings, SandboxServiceSettings


def model() -> Model:
    # Missing gateway settings fail startup, so the runtime never reports healthy without them.
    return build_model(load_config())


ModelDep = Annotated[Model, Depends(model, scope="lifespan")]


def sandbox_runner() -> SandboxRunner:
    # Sandbox settings are checked per run, so the runtime still starts without a sandbox
    # service; malformed settings fail startup.
    return OpenSandboxRunner(SandboxServiceSettings.model_validate({}))


SandboxRunnerDep = Annotated[SandboxRunner, Depends(sandbox_runner, scope="lifespan")]


def agents_path() -> Path | None:
    return AgentSettings.model_validate({}).agents_path


AgentsPathDep = Annotated[Path | None, Depends(agents_path, scope="lifespan")]
