# agent_harness

The coding agent: PydanticAI's tool loop (`build_agent`) with tools generated from `asf_tool_registry.TOOLS`; every tool call runs in the sandbox via `sandbox_client`. CLI: `asf-agent "<task>"` (`make agent TASK=...`).

- Don't write our own agent loop; use PydanticAI's (retries, tool validation, usage limits).
- Tool errors from the sandbox go back to the model as data (`{"error": ...}`) so it can recover; invalid arguments raise `ModelRetry`.
