from functools import partial

from asf_contracts.capabilities import CapabilityName

from asf_project_runtime.capabilities.capability_registry import CapabilityRegistry
from asf_project_runtime.capabilities.chat_capability import ChatCapability
from asf_project_runtime.capabilities.code_read_capability import CodeReadCapability
from asf_project_runtime.capabilities.code_write_capability import CodeWriteCapability
from asf_project_runtime.sandboxes.base import SandboxRunner

CHAT: CapabilityName = "chat"
CODE_READ: CapabilityName = "code_read"
CODE_WRITE: CapabilityName = "code_write"


def project_capabilities(sandboxes: SandboxRunner) -> CapabilityRegistry:
    registry = CapabilityRegistry()
    registry.register(CHAT, ChatCapability)
    registry.register(CODE_READ, partial(CodeReadCapability, sandboxes))
    registry.register(CODE_WRITE, partial(CodeWriteCapability, sandboxes))
    return registry
