# project_runtime

One per project, released as the harness (`harness/vX.Y.Z`): runs the project's agents and owns its conversations and data. Reaches only the LLM gateway and the sandbox service, and uses only its own project's sandboxes.

## Rules
- Users reach the runtime only through the control plane's forward, which reaches routes under `/public` and nothing else. Put a route there only if any user of the project may call it; everything else stays outside `/public`.
- The forward passes no credentials or cookies, and only content headers come back: don't rely on cookies, `Set-Cookie`, redirects or custom response headers.

## Planned features
Feature folders inside the app, each added when it is built:
- `harness`: the agent step loop: roles, prompts, tool-call handling, pause checks between steps.
- `memory`: agent memory, shared project memory, supervisor memory; proposal and approval of lessons.
- `context`: chooses what goes into each prompt from memory and the code index; context budgeting and task decomposition support.
- `tools`: the tools agents can call (read, edit, run, test) and their schemas.
- `sandboxes` (started as a module): runs commands in the project's own sandboxes through the sandbox service's SDK; the only code that may.
- `tasks`: the task board: tickets, status, owners, acceptance criteria, history.
- `events`: a record of every model call, action and decision, for replay and audit (likely OpenTelemetry traces and LangGraph checkpoints).
- `code_index`: file, module and function summaries with search, for selective retrieval. The code lives on the workspace volume only sandboxes mount, so building the index likely runs in the sandbox.
