from asf_contracts.capabilities import CHAT, CODE_READ, CODE_WRITE
from pydantic_ai_harness.work_log import WorkLogStore

from asf_project_runtime.capabilities.capability_registry import CapabilityRegistry
from asf_project_runtime.capabilities.chat_capability import ChatCapability
from asf_project_runtime.capabilities.code_read_capability import CodeReadCapability
from asf_project_runtime.capabilities.code_write_capability import CodeWriteCapability
from asf_project_runtime.repository.base import RepositoryStore
from asf_project_runtime.sandboxes.base import SandboxRunner


def project_capabilities(
    sandboxes: SandboxRunner, repository: RepositoryStore, work_logs: WorkLogStore
) -> CapabilityRegistry:
    registry = CapabilityRegistry()
    registry.register(CHAT, lambda _: ChatCapability())
    registry.register(
        CODE_READ,
        lambda names: CodeReadCapability(sandboxes, repository, attended=CHAT in names),
    )
    registry.register(
        CODE_WRITE,
        lambda names: CodeWriteCapability(sandboxes, repository, work_logs, attended=CHAT in names),
    )
    return registry
