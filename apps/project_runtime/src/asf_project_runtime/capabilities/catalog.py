from asf_contracts.capabilities import CHAT, CODE_READ, CODE_WRITE

from asf_project_runtime.capabilities.capability_registry import CapabilityRegistry
from asf_project_runtime.capabilities.chat_capability import ChatCapability
from asf_project_runtime.capabilities.code_read_capability import CodeReadCapability
from asf_project_runtime.capabilities.code_write_capability import CodeWriteCapability
from asf_project_runtime.sandboxes.base import SandboxRunner


def project_capabilities(sandboxes: SandboxRunner) -> CapabilityRegistry:
    registry = CapabilityRegistry()
    registry.register(CHAT, lambda _: ChatCapability())
    registry.register(CODE_READ, lambda _: CodeReadCapability(sandboxes))
    registry.register(
        CODE_WRITE, lambda names: CodeWriteCapability(sandboxes, attended=CHAT in names)
    )
    return registry
