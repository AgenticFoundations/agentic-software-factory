import os
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Self

import httpx
from asf_model_client import build_model, load_config
from dotenv import dotenv_values
from fastapi import Depends, FastAPI, Request
from pydantic import model_validator
from pydantic_ai.models import Model
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from asf_control_plane.db import DatabaseSettings, create_db_engine
from asf_control_plane.resources.kubernetes import (
    KubernetesResources,
    RuntimeGatewaySettings,
    RuntimeSandboxSettings,
    create_api_client,
)
from asf_control_plane.resources.opensandbox import OpenSandbox, SandboxServiceSettings
from asf_control_plane.runtime_access import RuntimeAccess, SharedRuntime
from asf_control_plane.sandbox_status import SandboxStatusReader

RoleModelFactory = Callable[[str], Model]
DEVELOPMENT_ONLY = "ASF_RUNTIME_URL is for development, outside the cluster, only."


def load_asf_env(path: str) -> None:
    # Only ASF_* keys, shell wins: other .env secrets must not reach child processes.
    for key, value in dotenv_values(path).items():
        if key.startswith("ASF_") and value is not None:
            os.environ.setdefault(key, value)


def role_model_factory(config_path: str) -> RoleModelFactory:
    config = load_config(config_path)
    models = {
        config.model_alias_for(role): build_model(config, role) for role in config.role_models
    }

    def model_for(role: str) -> Model:
        return models[config.model_alias_for(role)]

    return model_for


class RuntimeSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASF_RUNTIME_")

    # Development: the one runtime on the host that every project's requests go to. Unset, each
    # project's own runtime is reached in the cluster.
    url: str | None = None

    @model_validator(mode="after")
    def only_outside_the_cluster(self) -> Self:
        # In a deployment it would serve every project from one runtime, mixing their data.
        if self.url and not os.environ.get("ASF_KUBE_CONTEXT"):
            raise ValueError(DEVELOPMENT_ONLY)
        return self


def runtime_access(settings: RuntimeSettings, cluster: RuntimeAccess) -> RuntimeAccess:
    return SharedRuntime(settings.url.rstrip("/")) if settings.url else cluster


@asynccontextmanager
async def shared_objects(app: FastAPI) -> AsyncIterator[None]:
    # Built at startup, so bad config fails it. The engine connects lazily: a down database won't.
    load_asf_env(".env")
    state = app.state
    state.role_models = role_model_factory(os.environ.get("ASF_CONFIG_PATH", "config/asf.yaml"))
    runtime_settings = RuntimeSettings.model_validate({})
    gateway = RuntimeGatewaySettings.model_validate({})
    runtime_sandboxes = RuntimeSandboxSettings.model_validate({})
    state.sandbox_service = OpenSandbox(SandboxServiceSettings.model_validate({}))
    state.resources = KubernetesResources(create_api_client(), gateway, runtime_sandboxes)
    state.runtime_access = runtime_access(runtime_settings, state.resources)
    # No read timeout short enough to cut a chat stream while the agent waits on a slow model,
    # but a bound, so an abandoned stream can't hold a connection forever. No connection cap:
    # every open stream holds one, and a cap would report busy runtimes as unreachable.
    state.runtime_http = httpx.AsyncClient(
        timeout=httpx.Timeout(10, read=300),
        limits=httpx.Limits(max_connections=None, max_keepalive_connections=20),
    )
    state.engine = create_db_engine(DatabaseSettings.model_validate({}).url.get_secret_value())
    try:
        yield
    finally:
        await state.runtime_http.aclose()
        state.engine.dispose()


def get_role_model_factory(request: Request) -> RoleModelFactory:
    return request.app.state.role_models


def get_engine(request: Request) -> Engine:
    return request.app.state.engine


def get_session(engine: Annotated[Engine, Depends(get_engine)]) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


def get_sandbox_status_reader(request: Request) -> SandboxStatusReader:
    return request.app.state.sandbox_service


def get_runtime_access(request: Request) -> RuntimeAccess:
    return request.app.state.runtime_access


def get_runtime_http(request: Request) -> httpx.AsyncClient:
    return request.app.state.runtime_http


RoleModelFactoryDep = Annotated[RoleModelFactory, Depends(get_role_model_factory)]
SessionDep = Annotated[Session, Depends(get_session)]
SandboxStatusReaderDep = Annotated[SandboxStatusReader, Depends(get_sandbox_status_reader)]
RuntimeAccessDep = Annotated[RuntimeAccess, Depends(get_runtime_access)]
RuntimeHttpDep = Annotated[httpx.AsyncClient, Depends(get_runtime_http)]
