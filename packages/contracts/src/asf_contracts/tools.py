import re
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal, get_args

from pydantic import ConfigDict, TypeAdapter
from pydantic.dataclasses import dataclass
from pydantic_ai.tools import ToolDefinition

from asf_contracts.policies import NAME_PATTERN

# Must match the names the harness's coding tools register under.
CodingToolName = Literal["read_file", "write_file", "edit_file", "list_files", "grep", "shell"]

CODING_TOOL_NAMES: Final[tuple[CodingToolName, ...]] = get_args(CodingToolName)

CLIENT_TOOLS_SOURCE: Final = Path(__file__).parent / "client_tools"
EMPTY_CATALOG = "The client tool catalog is empty."
MISNAMED = "Client tool files must be named after their tool: "
INVALID_NAMES = "The client tool catalog has invalid names: "
CODING_NAMES = "Client tools reuse coding tool names: "


# Every key but the name has a default, so a misspelled one would be dropped without a word.
@dataclass(config=ConfigDict(extra="forbid"))
class _ClientToolFile(ToolDefinition):
    pass


_DEFINITION: Final = TypeAdapter(_ClientToolFile)


def load_client_tool_catalog(directory: Path) -> tuple[ToolDefinition, ...]:
    # One JSON file per tool, named after it, so a name can't appear twice.
    files = sorted(directory.glob("*.json"))
    tools: tuple[ToolDefinition, ...] = tuple(
        _DEFINITION.validate_json(path.read_bytes()) for path in files
    )
    if not tools:
        raise ValueError(EMPTY_CATALOG)
    checks = (
        (
            MISNAMED,
            [path.name for path, tool in zip(files, tools, strict=True) if tool.name != path.stem],
        ),
        (INVALID_NAMES, [tool.name for tool in tools if not re.fullmatch(NAME_PATTERN, tool.name)]),
        (CODING_NAMES, [tool.name for tool in tools if tool.name in CODING_TOOL_NAMES]),
    )
    for message, wrong in checks:
        if wrong:
            raise ValueError(message + ", ".join(wrong))
    return tools


CLIENT_TOOLS: Final = load_client_tool_catalog(CLIENT_TOOLS_SOURCE)

# The client tool names are read from files at import, which a type checker can't evaluate; it
# checks them as str.
if TYPE_CHECKING:
    ToolName = str
else:
    ToolName = Literal[(*CODING_TOOL_NAMES, *(tool.name for tool in CLIENT_TOOLS))]
