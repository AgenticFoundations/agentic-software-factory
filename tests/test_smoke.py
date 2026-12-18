import importlib


def test_the_sandbox_runtime_imports() -> None:
    importlib.import_module("asf_sandbox_runtime")
