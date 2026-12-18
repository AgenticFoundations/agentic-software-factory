"""Everything requests share, each built once at startup and closed at shutdown.

Each is a lifespan dependency: FastAPI builds it before serving, so bad configuration fails
startup, and tests replace it through `app.dependency_overrides` before starting the app.
"""

from collections.abc import AsyncIterator, Callable, Iterator
from typing import Annotated

import httpx
from asf_model_client import AppConfig, build_model, load_config
from fastapi import Depends
from pydantic_ai.models import Model
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from asf_control_plane.db import create_db_engine
from asf_control_plane.resources.kubernetes import KubernetesResources, create_api_client
from asf_control_plane.resources.opensandbox import OpenSandbox
from asf_control_plane.runtime_access import RuntimeAccess, SharedRuntime
from asf_control_plane.sandbox_status import SandboxStatusReader
from asf_control_plane.settings import (
    ClusterSettings,
    DatabaseSettings,
    HarnessSettings,
    RuntimeGatewaySettings,
    RuntimeSandboxSettings,
    SandboxServiceSettings,
)

RoleModelFactory = Callable[[str], Model]


def role_model_factory(config: AppConfig) -> RoleModelFactory:
    models = {
        config.model_alias_for(role): build_model(config, role) for role in config.role_models
    }

    def model_for(role: str) -> Model:
        return models[config.model_alias_for(role)]

    return model_for


def role_models() -> RoleModelFactory:
    return role_model_factory(load_config())


RoleModelFactoryDep = Annotated[RoleModelFactory, Depends(role_models, scope="lifespan")]


def engine() -> Iterator[Engine]:
    # Connects lazily: a database that is down doesn't fail startup.
    engine = create_db_engine(DatabaseSettings.model_validate({}).url.get_secret_value())
    yield engine
    engine.dispose()


EngineDep = Annotated[Engine, Depends(engine, scope="lifespan")]


def get_session(engine: EngineDep) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def cluster_settings() -> ClusterSettings:
    return ClusterSettings.model_validate({})


ClusterSettingsDep = Annotated[ClusterSettings, Depends(cluster_settings, scope="lifespan")]


def resources(cluster: ClusterSettingsDep) -> KubernetesResources:
    return KubernetesResources(
        create_api_client(cluster.kube_context),
        RuntimeGatewaySettings.model_validate({}),
        RuntimeSandboxSettings.model_validate({}),
    )


ResourcesDep = Annotated[KubernetesResources, Depends(resources, scope="lifespan")]


def sandbox_service() -> OpenSandbox:
    return OpenSandbox(SandboxServiceSettings.model_validate({}))


SandboxServiceDep = Annotated[OpenSandbox, Depends(sandbox_service, scope="lifespan")]
SandboxStatusReaderDep = Annotated[SandboxStatusReader, Depends(sandbox_service, scope="lifespan")]


def runtime_access(
    cluster: ClusterSettingsDep,
    in_cluster: Annotated[RuntimeAccess, Depends(resources, scope="lifespan")],
) -> RuntimeAccess:
    return SharedRuntime(cluster.runtime_url.rstrip("/")) if cluster.runtime_url else in_cluster


RuntimeAccessDep = Annotated[RuntimeAccess, Depends(runtime_access, scope="lifespan")]


async def runtime_http() -> AsyncIterator[httpx.AsyncClient]:
    # No read timeout short enough to cut a chat stream while the agent waits on a slow model,
    # but a bound, so an abandoned stream can't hold a connection forever. No connection cap:
    # every open stream holds one, and a cap would report busy runtimes as unreachable.
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(10, read=300),
        limits=httpx.Limits(max_connections=None, max_keepalive_connections=20),
    ) as client:
        yield client


RuntimeHttpDep = Annotated[httpx.AsyncClient, Depends(runtime_http, scope="lifespan")]


def harness_version() -> str:
    return HarnessSettings.model_validate({}).version


HarnessVersionDep = Annotated[str, Depends(harness_version, scope="lifespan")]
