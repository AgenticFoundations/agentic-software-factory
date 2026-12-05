import importlib

import pytest

PACKAGES = [
    "asf_control_plane",
    "asf_model_client",
    "asf_sandbox_client",
    "asf_evaluation",
    "asf_sandbox_runtime",
    "asf_tool_registry",
    "asf_agent_harness",
]


@pytest.mark.parametrize("name", PACKAGES)
def test_package_imports(name: str) -> None:
    importlib.import_module(name)
