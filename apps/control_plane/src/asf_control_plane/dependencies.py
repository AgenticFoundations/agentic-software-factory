import os
from collections.abc import Callable
from functools import lru_cache

from asf_model_client import build_model, load_config
from dotenv import dotenv_values
from pydantic_ai.models import Model

RoleModelFactory = Callable[[str], Model]


def load_asf_env(path: str) -> None:
    # Only ASF_* keys, and the shell wins: other .env entries stay out of the process
    # environment, which child processes would inherit.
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
