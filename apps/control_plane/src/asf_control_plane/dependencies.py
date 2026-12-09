import os
from collections.abc import Callable, Iterator
from functools import lru_cache
from typing import Annotated

from asf_model_client import build_model, load_config
from dotenv import dotenv_values
from fastapi import Depends
from kubernetes import client
from kubernetes import config as kube_config
from pydantic_ai.models import Model
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from asf_control_plane.db import DatabaseSettings, create_db_engine

RoleModelFactory = Callable[[str], Model]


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


@lru_cache
def get_kube_client() -> client.ApiClient:
    load_asf_env(".env")
    # A kubeconfig context outside the cluster; unset inside it, where the pod's service account
    # is used.
    context = os.environ.get("ASF_KUBE_CONTEXT")
    configuration = client.Configuration()
    if context:
        kube_config.load_kube_config(context=context, client_configuration=configuration)
    else:
        kube_config.load_incluster_config(client_configuration=configuration)
    # No silent retries (urllib3 would retry three times), so a call never outlasts its timeout.
    configuration.retries = False
    return client.ApiClient(configuration)
