from typing import Annotated
from uuid import UUID

from fastapi import Path

from asf_control_plane.common import EXAMPLE_PROJECT_ID

ProjectIdPath = Annotated[
    UUID,
    Path(description="Project id, assigned when it was created.", examples=[EXAMPLE_PROJECT_ID]),
]
