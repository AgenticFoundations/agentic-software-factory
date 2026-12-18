from typing import Annotated

from fastapi import Depends, Request

from asf_project_runtime.agents.service import Model
from asf_project_runtime.sandboxes.base import SandboxRunner


def get_request_model(request: Request) -> Model:
    return request.app.state.model


def get_sandbox_runner(request: Request) -> SandboxRunner:
    return request.app.state.sandbox_runner


ModelDep = Annotated[Model, Depends(get_request_model)]
SandboxRunnerDep = Annotated[SandboxRunner, Depends(get_sandbox_runner)]
