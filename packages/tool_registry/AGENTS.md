# tool_registry

Tools agents can call, one file per tool: `<Tool>Request` (what the agent sends) and `<Tool>Result` (what comes back). The sandbox helper runs them and replies with `HelperReply`.

- Pydantic only: the helper inside the sandbox imports this package. Routing / permissions code (later) goes in a separate module the helper never imports.
- Additive changes only: add optional fields; never rename, remove or retype (older runtimes and helpers must keep working).
- Every model has a docstring; every field has `Field(description=..., examples=[...])`. Descriptions are what the model reads.
