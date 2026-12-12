from uuid import UUID

from sqlalchemy.orm import Session

from asf_control_plane.projects.service import get_project
from asf_control_plane.sandbox_status import SandboxStatusReader
from asf_control_plane.sandboxes.schemas import Sandbox


def list_sandboxes(
    reader: SandboxStatusReader, project_id: UUID | None, limit: int, cursor: str | None
) -> tuple[list[Sandbox], str | None]:
    statuses, next_cursor = reader.list_sandboxes(project_id, limit, cursor)
    return [Sandbox.model_validate(s, from_attributes=True) for s in statuses], next_cursor


def list_project_sandboxes(
    session: Session, reader: SandboxStatusReader, project_id: UUID, limit: int, cursor: str | None
) -> tuple[list[Sandbox], str | None]:
    get_project(session, project_id)
    # Nothing is held in the database while the sandbox service is called.
    session.close()
    return list_sandboxes(reader, project_id, limit, cursor)
