from asf_contracts.policies import POLICIES, PolicyName
from asf_http.api import RequestModel
from pydantic import BaseModel, Field

from asf_control_plane.common import SLUG_FORMAT, SLUG_PATTERN, AgentId, Page, ProjectId, Timestamp

# Control characters don't survive the published config intact (U+0085 becomes a space), and
# invisible or direction-changing characters would let one name pass for another.
NAME_PATTERN = r"^[^\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]*$"
EXAMPLE_KEY = "greeting"


class AgentDefinition(BaseModel):
    """A kind of agent that projects can use."""

    key: str = Field(
        pattern=SLUG_PATTERN,
        description=f"Stable identifier; used to add the agent to a project. {SLUG_FORMAT}",
        examples=[EXAMPLE_KEY],
    )
    name: str = Field(description="Human-readable name.", examples=["Greeting agent"])
    description: str = Field(
        description="What the agent is for.", examples=["Greets you and answers briefly."]
    )
    system_prompt: str = Field(
        description="Instructions the agent starts every task with.",
        examples=["You are the greeting agent of a software project."],
    )
    permission_policy: PolicyName = Field(examples=[POLICIES[0].name])
    tools: list[str] = Field(
        description="Names of the tools the agent may call.",
        examples=[["read_file", "write_file", "shell"]],
    )
    capabilities: list[str] = Field(
        description="How users interact with it. `chat`: direct messages.", examples=[["chat"]]
    )


class AgentDefinitionList(BaseModel):
    """Every agent definition."""

    items: list[AgentDefinition] = Field(description="Agent definitions ordered by key.")


class ProjectAgentCreate(RequestModel):
    """An agent to add to a project."""

    agent_key: str = Field(
        pattern=SLUG_PATTERN,
        description=f"Key of the agent definition to instantiate. {SLUG_FORMAT}",
        examples=[EXAMPLE_KEY],
    )
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=60,
        pattern=NAME_PATTERN,
        description="Unique within the project; defaults to `<agent_key>-<n>`. No control or "
        "invisible formatting characters.",
        examples=["greeter"],
    )


class ProjectAgent(BaseModel):
    """An instance of an agent definition in a project."""

    id: AgentId = Field(description="Unique id, assigned by the server.")
    project_id: ProjectId = Field(description="Id of the project the agent belongs to.")
    agent_key: str = Field(
        description="Key of the agent definition it instantiates.", examples=[EXAMPLE_KEY]
    )
    name: str = Field(description="Name unique within the project.", examples=["greeting-1"])
    created_at: Timestamp = Field(description="When it was added (UTC).")


class ProjectAgentList(Page):
    """A paginated collection of a project's agents."""

    items: list[ProjectAgent] = Field(description="Agents ordered by name.")
