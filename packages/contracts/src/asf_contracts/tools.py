from typing import Final, Literal, get_args

# Must match the names the harness's tools register under.
CodingToolName = Literal["read_file", "write_file", "edit_file", "list_files", "grep", "shell"]
# Answered by the user's client.
ClientToolName = Literal["ask_user_question"]
ToolName = Literal[CodingToolName, ClientToolName]

CODING_TOOL_NAMES: Final[tuple[CodingToolName, ...]] = get_args(CodingToolName)
