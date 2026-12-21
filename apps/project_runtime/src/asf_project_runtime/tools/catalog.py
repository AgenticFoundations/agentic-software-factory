from pydantic_ai.toolsets import FunctionToolset

from asf_project_runtime.tools.clock import get_current_time
from asf_project_runtime.tools.tool_registry import ToolRegistry


def project_tools() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register("get_current_time", lambda: FunctionToolset([get_current_time]))
    return registry
