from pathlib import Path
from uuid import UUID

import structlog
import yaml
from asf_contracts.agents import PublishedAgent, ToolOverride
from asf_contracts.capabilities import CapabilityName
from asf_contracts.policies import PolicyName
from asf_contracts.skills import SkillName
from asf_contracts.tools import ToolName
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Connection, func, select
from sqlalchemy.orm import Session

from asf_control_plane.agents.entities import NAME_CONSTRAINT, ProjectAgentRecord
from asf_control_plane.agents.errors import (
    MAX_AGENTS_PER_PROJECT,
    AgentDefinitionNotFoundError,
    AgentLimitReachedError,
    AgentNameTakenError,
    AgentsReadOnlyError,
    ProjectAgentNotFoundError,
)
from asf_control_plane.agents.schemas import ProjectAgentCreate
from asf_control_plane.common import SLUG_PATTERN
from asf_control_plane.db import commit_unique
from asf_control_plane.pagination import paginate
from asf_control_plane.projects.service import GONE, get_project, get_project_for_update

log = structlog.stdlib.get_logger(__name__)

# One YAML file per agent definition; the file name is its key. Keys are never removed or renamed:
# projects keep the agents they added.
DEFINITIONS_DIR = Path(__file__).parent / "definitions"


UNLISTED_OVERRIDE = "tool_overrides names tools not listed in tools: {names}"


# Strict only here: a runtime must still read overrides a newer control plane writes.
class DefinitionToolOverride(ToolOverride):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AgentDefinitionFile(BaseModel):
    # A typo in a file must fail at startup instead of silently dropping the field.
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=SLUG_PATTERN)
    name: str
    description: str
    system_prompt: str
    permission_policy: PolicyName
    tools: list[ToolName]
    tool_overrides: dict[ToolName, DefinitionToolOverride] = Field(default_factory=dict)
    capabilities: list[CapabilityName]
    skills: list[SkillName]

    @model_validator(mode="after")
    def _overrides_name_listed_tools(self) -> "AgentDefinitionFile":
        if unlisted := sorted(self.tool_overrides.keys() - set(self.tools)):
            raise ValueError(UNLISTED_OVERRIDE.format(names=unlisted))
        return self


def load_catalog(directory: Path) -> dict[str, AgentDefinitionFile]:
    return {
        path.stem: AgentDefinitionFile.model_validate(
            {**yaml.safe_load(path.read_text(encoding="utf-8")), "key": path.stem}
        )
        for path in directory.glob("*.yaml")
    }


CATALOG = load_catalog(DEFINITIONS_DIR)


def list_definitions() -> list[AgentDefinitionFile]:
    return sorted(CATALOG.values(), key=lambda d: d.key)


def get_definition(key: str) -> AgentDefinitionFile:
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
        raise AgentsReadOnlyError
    definition = get_definition(new_agent.agent_key)
    count = session.scalars(
        select(func.count()).where(ProjectAgentRecord.project_id == project.id)
    ).one()
    if count >= MAX_AGENTS_PER_PROJECT:
        raise AgentLimitReachedError
    agent = ProjectAgentRecord(
        project_id=project.id,
        agent_key=definition.key,
        name=new_agent.name or default_name(session, project.id, definition.key),
    )
    session.add(agent)
    commit_unique(session, NAME_CONSTRAINT, AgentNameTakenError)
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
        raise AgentsReadOnlyError
    session.delete(find_agent(session, project_id, agent_id))
    session.commit()
    log.info("agent_removed", log_id="a72e05", agent_id=str(agent_id))


def published_agents(connection: Connection) -> dict[UUID, tuple[PublishedAgent, ...]]:
    """Every project's agents with their definitions, each project's ordered by name."""
    agents: dict[UUID, list[PublishedAgent]] = {}
    rows = connection.execute(
        select(
            ProjectAgentRecord.project_id,
            ProjectAgentRecord.id,
            ProjectAgentRecord.agent_key,
            ProjectAgentRecord.name,
        ).order_by(ProjectAgentRecord.name)
    )
    for row in rows:
        definition = CATALOG.get(row.agent_key)
        if definition is None:
            # Skipped rather than failing every project, e.g. while replicas of different versions
            # run side by side during a deploy.
            log.warning(
                "agent_definition_missing",
                log_id="9b2e4d",
                agent_id=str(row.id),
                agent_key=row.agent_key,
            )
            continue
        agents.setdefault(row.project_id, []).append(
            PublishedAgent(
                id=row.id,
                agent_key=row.agent_key,
                name=row.name,
                system_prompt=definition.system_prompt,
                tools=tuple(definition.tools),
                tool_overrides=definition.tool_overrides,
                capabilities=tuple(definition.capabilities),
                skills=tuple(definition.skills),
                permission_policy=definition.permission_policy,
            )
        )
    return {project_id: tuple(project_agents) for project_id, project_agents in agents.items()}
