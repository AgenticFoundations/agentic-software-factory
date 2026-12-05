"""Shared FastAPI dependencies. Tests replace these with app.dependency_overrides."""

import os
from collections.abc import Callable
from functools import lru_cache

from asf_model_client import AppConfig, build_model, load_config
from pydantic_ai.models import Model

from asf_control_plane.cluster import Cluster, ClusterSettings

RoleModelFactory = Callable[[str], Model]


@lru_cache
def get_config() -> AppConfig:
    """Loaded once. The control plane (not the shared package) chooses to read .env."""
    return load_config(os.environ.get("ASF_CONFIG_PATH", "config/asf.yaml"), env_file=".env")


@lru_cache(maxsize=32)  # bounded: roles come from requests
def _model_for_role(role: str) -> Model:
    return build_model(get_config(), role)


def get_role_model_factory() -> RoleModelFactory:
    get_config()  # fail fast on bad config
    return _model_for_role


@lru_cache
def get_cluster() -> Cluster:
    """Connects on first use (not at startup), so the API runs without a cluster."""
    return Cluster.connect(ClusterSettings())
