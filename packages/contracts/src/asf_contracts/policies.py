from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Final, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class PermissionPolicy(BaseModel):
    """What an agent may do in the repository."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    description: str


POLICY_LIST = TypeAdapter(list[PermissionPolicy])


def dump_policies(policies: Sequence[PermissionPolicy]) -> str:
    # ASCII-only: the API server's YAML parser rejects request bodies carrying astral code
    # points, which is how non-ASCII characters would otherwise reach it.
    dumped = [policy.model_dump(mode="json") for policy in policies]
    return yaml.safe_dump(dumped, sort_keys=False)


def load_policies(text: str) -> list[PermissionPolicy]:
    return POLICY_LIST.validate_python(yaml.safe_load(text) or [])


POLICY_FILE: Final = Path(__file__).parent / "policies.yaml"
POLICIES: Final = tuple(load_policies(POLICY_FILE.read_text(encoding="utf-8")))

# The names exist only at runtime, so the type checker sees the plain string they are.
if TYPE_CHECKING:
    PolicyName = str
else:
    PolicyName = Annotated[
        Literal[tuple(policy.name for policy in POLICIES)],
        Field(
            description="What the agent may do in the repository.\n\n"
            + "\n".join(f"- `{policy.name}`: {policy.description}" for policy in POLICIES)
        ),
    ]
