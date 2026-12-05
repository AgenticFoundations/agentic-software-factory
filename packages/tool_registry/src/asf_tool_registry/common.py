"""Limits and types shared by all sandbox tools."""

from typing import Annotated

from pydantic import Field

MAX_TIMEOUT_SECONDS = 1800
MAX_OUTPUT_BYTES = 1_000_000

RelativePath = Annotated[
    str,
    Field(
        min_length=1,
        max_length=1024,
        description="Path relative to the workspace root. Must stay inside the workspace.",
        examples=["src/app.py"],
    ),
]
