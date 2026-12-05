import os
from collections.abc import Callable
from functools import lru_cache, partial

from asf_model_client import build_model, load_config
from dotenv import load_dotenv
from pydantic_ai.models import Model

RoleModelFactory = Callable[[str], Model]


@lru_cache
def get_role_model_factory() -> RoleModelFactory:
    load_dotenv(".env")  # the control plane opts in to .env; shared packages read only the env
    config = load_config(os.environ.get("ASF_CONFIG_PATH", "config/asf.yaml"))
    return lru_cache(maxsize=32)(partial(build_model, config))  # bounded: roles come from requests
