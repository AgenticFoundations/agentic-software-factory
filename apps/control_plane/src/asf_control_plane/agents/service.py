from pathlib import Path
from uuid import UUID

import structlog
import yaml
from psycopg.errors import UniqueViolation
from pydantic import ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from asf_control_plane.agents.entities import NAME_CONSTRAINT, ProjectAgentRecord
from asf_control_plane.agents.errors import (
    AgentDefinitionNotFoundError,
    AgentNameTakenError,
    ProjectAgentNotFoundError,
)
from asf_control_plane.agents.schemas import AgentDefinition, ProjectAgentCreate
from asf_control_plane.pagination import paginate
from asf_control_plane.projects.errors import ProjectDeletedError
from asf_control_plane.projects.service import GONE, get_project, get_project_for_update

log = structlog.stdlib.get_logger(__name__)

# One YAML file per universal agent; the file name is its key. Keys are never removed or renamed:
# projects keep the agents they added.
DEFINITIONS_DIR = Path(__file__).parent / "definitions"


class DefinitionFile(AgentDefinition):
    # A typo in a file must fail at startup instead of silently dropping the field.
    model_config = ConfigDict(extra="forbid")


def load_catalog(directory: Path) -> dict[str, AgentDefinition]:
    return {
        path.stem: DefinitionFile.model_validate(
            {**yaml.safe_load(path.read_text()), "key": path.stem}
        )
        for path in sorted(directory.glob("*.yaml"))
    }


CATALOG = load_catalog(DEFINITIONS_DIR)


def list_definitions() -> list[AgentDefinition]:
    return sorted(CATALOG.values(), key=lambda d: d.key)


def get_definition(key: str) -> AgentDefinition:
    definition = CATALOG.get(key)
    if definition is None:
        raise AgentDefinitionNotFoundError
    return definition


def default_name(session: Session, project_id: UUID, agent_key: str) -> str:
    taken = set(
        session.scalars(
            select(ProjectAgentRecord.name).where(ProjectAgentRecord.project_id == project_id)
        )
    )
    n = 1
    while f"{agent_key}-{n}" in taken:
        n += 1
    return f"{agent_key}-{n}"


def add_agent(
    session: Session, project_id: UUID, new_agent: ProjectAgentCreate
) -> ProjectAgentRecord:
    # The project's row lock makes concurrent adds pick default names one after the other.
    project = get_project_for_update(session, project_id)
    if project.state in GONE:
        raise ProjectDeletedError
    definition = get_definition(new_agent.agent_key)
    agent = ProjectAgentRecord(
        project_id=project.id,
        agent_key=definition.key,
        name=new_agent.name or default_name(session, project.id, definition.key),
    )
    session.add(agent)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        orig = exc.orig
        if isinstance(orig, UniqueViolation) and orig.diag.constraint_name == NAME_CONSTRAINT:
            raise AgentNameTakenError from exc
        raise
    session.refresh(agent)
    log.info("agent_added", log_id="3f8a1c", agent_id=str(agent.id), agent_key=agent.agent_key)
    return agent


def list_agents(
    session: Session, project_id: UUID, limit: int, cursor: str | None
) -> tuple[list[ProjectAgentRecord], str | None]:
    get_project(session, project_id)
    query = (
        select(ProjectAgentRecord)
        .where(ProjectAgentRecord.project_id == project_id)
        .order_by(ProjectAgentRecord.name, ProjectAgentRecord.id)
    )
    return paginate(session, query, limit, cursor)


def find_agent(session: Session, project_id: UUID, agent_id: UUID) -> ProjectAgentRecord:
    agent = session.get(ProjectAgentRecord, agent_id)
    if agent is None or agent.project_id != project_id:
        raise ProjectAgentNotFoundError
    return agent


def get_agent(session: Session, project_id: UUID, agent_id: UUID) -> ProjectAgentRecord:
    get_project(session, project_id)
    return find_agent(session, project_id, agent_id)


def remove_agent(session: Session, project_id: UUID, agent_id: UUID) -> None:
    project = get_project_for_update(session, project_id)
    if project.state in GONE:
        raise ProjectDeletedError
    session.delete(find_agent(session, project_id, agent_id))
    session.commit()
    log.info("agent_removed", log_id="a72e05", agent_id=str(agent_id))
