from asf_contracts.tools import GET_CURRENT_TIME
from pydantic_ai.toolsets import FunctionToolset

from asf_project_runtime.tools.clock import get_current_time
from asf_project_runtime.tools.tool_registry import ToolRegistry


def project_tools() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(GET_CURRENT_TIME, lambda: FunctionToolset([get_current_time]))
    return registry
