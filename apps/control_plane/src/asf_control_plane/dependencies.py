"""Shared FastAPI dependencies. Tests replace these with app.dependency_overrides."""

import os
from collections.abc import Callable
from functools import lru_cache
from typing import Annotated

from asf_model_client import AppConfig, build_model, load_config
from fastapi import Depends
from pydantic_ai.models import Model

ModelFactory = Callable[[str], Model]


@lru_cache
def get_config() -> AppConfig:
    return load_config(os.environ.get("ASF_CONFIG", "config/asf.yaml"))


def get_model_factory(config: Annotated[AppConfig, Depends(get_config)]) -> ModelFactory:
    return lambda role: build_model(config, role)
