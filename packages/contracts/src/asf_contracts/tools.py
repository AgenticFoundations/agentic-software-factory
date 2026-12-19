from typing import Final, Literal, get_args

# Must match the names the harness's coding tools register under.
ToolName = Literal["read_file", "write_file", "edit_file", "list_files", "grep", "shell"]

TOOL_NAMES: Final[tuple[ToolName, ...]] = get_args(ToolName)
