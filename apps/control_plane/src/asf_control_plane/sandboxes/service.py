from uuid import UUID

from sqlalchemy.orm import Session

from asf_control_plane.projects.service import get_project
from asf_control_plane.sandbox_status import SandboxStatus, SandboxStatusReader


def list_project_sandboxes(
    session: Session, reader: SandboxStatusReader, project_id: UUID, limit: int, cursor: str | None
) -> tuple[list[SandboxStatus], str | None]:
    get_project(session, project_id)
    # Nothing is held in the database while the sandbox service is called.
    session.close()
    return reader.list_sandboxes(project_id, limit, cursor)
