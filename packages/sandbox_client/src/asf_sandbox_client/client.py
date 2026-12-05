"""Run tools in a sandbox: send one request to the helper, get its typed result back."""

from collections.abc import Callable

from asf_tool_registry import RESULT_TYPES, HelperReply
from pydantic import BaseModel, ValidationError

# Sends one JSON line to the sandbox helper and returns what it printed.
Transport = Callable[[str], str]


class SandboxError(Exception):
    """The tool could not run: a helper error (e.g. `not_found`) or a broken exec."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class SandboxClient:
    """Typed access to one sandbox. The transport decides how the helper is reached."""

    def __init__(self, transport: Transport) -> None:
        self._transport = transport

    def execute(self, request: BaseModel) -> BaseModel:
        """Run a tool request (e.g. `RunCommandRequest`) and return its result model."""
        result_type = RESULT_TYPES[type(request)]
        raw = self._transport(request.model_dump_json())
        try:
            reply = HelperReply.model_validate_json(raw)
        except ValidationError as exc:
            raise SandboxError("bad_reply", raw[:500] or str(exc)) from exc
        if reply.error is not None:
            raise SandboxError(reply.error.code, reply.error.message)
        return result_type.model_validate(reply.result)
