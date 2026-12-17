import re
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Final, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class PermissionPolicy(BaseModel):
    """What an agent may do in the repository."""

    # Frozen only: an older runtime must accept a policy that gains a field.
    model_config = ConfigDict(frozen=True)

    name: str
    description: str


PERMISSION_POLICIES = TypeAdapter(list[PermissionPolicy])


def dump_policies(policies: Sequence[PermissionPolicy]) -> str:
    # Keep the default ASCII-only output: the Kubernetes client JSON-encodes the ConfigMap it
    # applies, astral characters become surrogate escapes, and the API server's YAML parser
    # rejects those.
    dumped = [policy.model_dump(mode="json") for policy in policies]
    return yaml.safe_dump(dumped, sort_keys=False)


def load_policies(text: str) -> list[PermissionPolicy]:
    return PERMISSION_POLICIES.validate_python(yaml.safe_load(text) or [])


POLICIES_SOURCE: Final = Path(__file__).parent / "policies.yaml"
NAME_PATTERN: Final = r"^[a-z][a-z0-9_]*$"
EMPTY_CATALOG = "The policy catalog is empty."
REPEATED_NAMES = "The policy catalog repeats names: "
INVALID_NAMES = "The policy catalog has invalid names: "


def load_policy_catalog(text: str) -> tuple[PermissionPolicy, ...]:
    policies = tuple(load_policies(text))
    if not policies:
        raise ValueError(EMPTY_CATALOG)
    names = [policy.name for policy in policies]
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise ValueError(REPEATED_NAMES + ", ".join(repeated))
    invalid = [name for name in names if not re.fullmatch(NAME_PATTERN, name)]
    if invalid:
        raise ValueError(INVALID_NAMES + ", ".join(invalid))
    return policies


POLICIES: Final = load_policy_catalog(POLICIES_SOURCE.read_text(encoding="utf-8"))

# The names are read from a file at import, which a type checker can't evaluate; it checks
# them as str.
if TYPE_CHECKING:
    PolicyName = str
else:
    PolicyName = Annotated[
        Literal[tuple(policy.name for policy in POLICIES)],
        Field(
            description="What the agent may do in the repository.\n\n"
            + "\n".join(f"- `{policy.name}`: {policy.description}" for policy in POLICIES),
            examples=[POLICIES[0].name],
        ),
    ]
