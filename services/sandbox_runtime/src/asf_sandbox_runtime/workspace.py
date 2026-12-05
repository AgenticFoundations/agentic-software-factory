"""Workspace paths and the error every tool raises.

Every path is resolved (symlinks included) and must stay inside the workspace root.
"""

from pathlib import Path

from asf_tool_registry import HelperErrorCode


class ActionError(Exception):
    """An action failed for a reason the caller should see."""

    def __init__(self, code: HelperErrorCode, message: str) -> None:
        super().__init__(message)
        self.code: HelperErrorCode = code
        self.message = message


def resolve(root: Path, relative: str) -> Path:
    """Absolute path for `relative`, refusing anything that escapes `root`."""
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ActionError("outside_workspace", relative)
    return path
