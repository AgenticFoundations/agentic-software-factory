import asyncio
import importlib
import shutil

import pytest

LIBRARIES = ["pydantic_ai_harness", "logfire", "pydantic_evals"]


@pytest.mark.parametrize("name", LIBRARIES)
def test_library_imports(name: str) -> None:
    importlib.import_module(name)


async def test_bd_reports_its_pinned_version() -> None:
    bd = shutil.which("bd")
    assert bd, "bd 1.4.0 is missing: see README prerequisites"
    proc = await asyncio.create_subprocess_exec(
        bd,
        "version",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, _ = await proc.communicate()
    assert "1.4.0" in stdout.decode()
