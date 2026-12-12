import os
from collections.abc import Callable, Iterator
from functools import lru_cache
from typing import Annotated, Self

import httpx
from asf_model_client import build_model, load_config
from dotenv import dotenv_values
from fastapi import Depends
from pydantic import model_validator
from pydantic_ai.models import Model
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from asf_control_plane.db import DatabaseSettings, create_db_engine
from asf_control_plane.resources.interface import Resources, SandboxProvider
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


@lru_cache
def get_role_model_factory() -> RoleModelFactory:
    load_asf_env(".env")
    config = load_config(os.environ.get("ASF_CONFIG_PATH", "config/asf.yaml"))
    models = {
        config.model_alias_for(role): build_model(config, role) for role in config.role_models
    }

    def model_for(role: str) -> Model:
        return models[config.model_alias_for(role)]

    return model_for


@lru_cache
def get_engine() -> Engine:
    load_asf_env(".env")
    return create_db_engine(DatabaseSettings.model_validate({}).url.get_secret_value())


def get_session(engine: Annotated[Engine, Depends(get_engine)]) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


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


@lru_cache
def get_runtime_gateway() -> RuntimeGatewaySettings:
    load_asf_env(".env")
    return RuntimeGatewaySettings.model_validate({})


@lru_cache
def get_runtime_sandbox_service() -> RuntimeSandboxSettings:
    load_asf_env(".env")
    return RuntimeSandboxSettings.model_validate({})


@lru_cache
def get_kubernetes() -> KubernetesResources:
    load_asf_env(".env")
    return KubernetesResources(
        create_api_client(), get_runtime_gateway(), get_runtime_sandbox_service()
    )


def get_resources() -> Resources:
    return get_kubernetes()


@lru_cache
def get_sandbox_service() -> OpenSandbox:
    load_asf_env(".env")
    return OpenSandbox(SandboxServiceSettings.model_validate({}))


def get_sandbox_provider() -> SandboxProvider:
    return get_sandbox_service()


def get_sandbox_status_reader() -> SandboxStatusReader:
    return get_sandbox_service()


SandboxStatusReaderDep = Annotated[SandboxStatusReader, Depends(get_sandbox_status_reader)]


@lru_cache
def get_runtime_access() -> RuntimeAccess:
    load_asf_env(".env")
    if url := RuntimeSettings().url:
        return SharedRuntime(url.rstrip("/"))
    return get_kubernetes()


@lru_cache
def get_runtime_http() -> httpx.AsyncClient:
    # No read timeout short enough to cut a chat stream while the agent waits on a slow model,
    # but a bound, so an abandoned stream can't hold a connection forever. No connection cap:
    # every open stream holds one, and a cap would report busy runtimes as unreachable.
    return httpx.AsyncClient(
        timeout=httpx.Timeout(10, read=300),
        limits=httpx.Limits(max_connections=None, max_keepalive_connections=20),
    )


RuntimeAccessDep = Annotated[RuntimeAccess, Depends(get_runtime_access)]
RuntimeHttpDep = Annotated[httpx.AsyncClient, Depends(get_runtime_http)]
