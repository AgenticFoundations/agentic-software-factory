"""Entry point: `python -m asf_sandbox_runtime`.

Reads one tool request as one JSON line on stdin (Kubernetes exec can't close stdin, so it
can't wait for end of input) and prints one `HelperReply` as JSON on stdout.
The runtime calls it through Kubernetes exec (`asf_sandbox_client`).
"""

import os
import sys
from pathlib import Path

from asf_tool_registry import HelperError, HelperReply, ToolRequest
from pydantic import TypeAdapter, ValidationError

from asf_sandbox_runtime.tools import perform
from asf_sandbox_runtime.workspace import ActionError

ACTION = TypeAdapter[ToolRequest](ToolRequest)


def handle(raw: str, root: Path) -> HelperReply:
    try:
        result = perform(root, ACTION.validate_json(raw))
    except ValidationError as exc:
        return HelperReply(error=HelperError(code="invalid_request", message=str(exc)))
    except ActionError as exc:
        return HelperReply(error=HelperError(code=exc.code, message=exc.message))
    return HelperReply(result=result.model_dump(mode="json"))


def main() -> None:
    root = Path(os.environ.get("ASF_WORKSPACE", "/workspace"))
    sys.stdout.write(handle(sys.stdin.readline(), root).model_dump_json(exclude_none=True))


if __name__ == "__main__":
    main()
