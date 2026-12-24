---
name: deep-review
description: Exhaustive, high-confidence review of an ASF PR, branch or diff. Fans out 3–5 parallel read-only reviewer agents across non-overlapping lanes (correctness, security and sandbox isolation, architecture boundaries, PR completeness, simplification and library-first, weak-model robustness, performance and cost, tests, API contract and docs, naming, house rules), each returning severity-ranked, file:line-cited findings, then synthesizes one deduped, prioritized action set. Use when the user asks to "review this PR thoroughly", "do a deep review", "make sure this is perfect", or invokes `/deep-review`. For a quick single-pass review, use `/code-review` instead.
version: 1.4.0
---

# Deep Review (ASF)

A multi-agent review for changes to the Agentic Software Factory that must be right. Parallel read-only reviewers each go deep on one **non-overlapping lane**, all grounded in the same explicit diff; the findings are then merged into one prioritized action set.

Machines already enforce a lot here: `make check` covers lint, format, types, dead code, complexity, duplication, import cycles, import-linter boundaries, dependencies, vulnerabilities, secrets, tests and 80% coverage. Ruff also enforces docstring presence and format (Google style), type annotations, unused arguments, security patterns and more (rules in `pyproject.toml`), and `tests/test_openapi_docs.py` enforces the OpenAPI conventions it can see. For `apps/web`, `make check` also runs tsc, ESLint (type-aware, React, accessibility, import boundaries, Tailwind tokens, no raw colors), Prettier, knip, jscpd, `pnpm audit`, Vitest with 80% coverage and the theme contrast test, and fails when the generated API client is out of date (rules in `apps/web/AGENTS.md`). **Reviewers must not re-report what `make check` enforces.** Their job is what tools can't judge: whether a comment, docstring or description says something worth saying.

## When this skill applies

- The user wants a thorough or multi-agent review, or a "must be perfect" bar.
- The change touches the control plane, sandboxes, credentials, model access, the API contract, or a boundary between components.

**Not for:** a quick pass on a small diff (use `/code-review`), or a security-only audit (use `/security-review`; the security lane here mirrors it).

## Steps

1. **Pin the scope first.**
   - `git fetch`, then review the merge-base diff: `git diff origin/main...HEAD` (three dots), not the working tree.
   - Check `git log origin/main..HEAD --oneline` for merges and reverts. Tell reviewers not to flag the absence of reverted work.
   - Read the PR (`gh pr view`). It follows `.github/pull_request_template.md`: capture the **title**, Summary, Reasoning, Changes and Checks. The title and Changes list are the requirements.
   - Run `make check` once. If it fails, report that first; reviewers then skip anything it covers.
   - Read the root `AGENTS.md` and the `AGENTS.md` of every changed folder. Note the architecture reviewers need so they don't flag intentional design.

2. **Choose the lanes and group them into 3–5 agents.** Pick the relevant lanes from the catalog, then group related lanes so each agent covers 2–3 of them. Use 3 agents for a small diff and up to 5 for a large one. Groups must not overlap; never give two agents the same focus.
   - **Always include:** Naming & clarity, Architecture boundaries, House rules.
   - **Include whenever the change touches credentials, sandboxes, Kubernetes, model access, logging or the API:** Security & sandbox isolation.
   - **Naming improvement is opt-in.** Ask once: "Want naming-improvement suggestions (concrete renames so the code reads without comments)?" Skip it if declined.
   - **Default grouping** (adjust to the change):
     1. Correctness & failure paths + Tests
     2. Security & sandbox isolation + Architecture boundaries
     3. Simplification & library-first + House rules + Naming & clarity
     4. API contract & docs + PR completeness (if the API or docs changed)
     5. Weak-model robustness + Performance & cost, or Traceability & evaluation (if agents, models or scoring changed)

3. **Launch the agents in parallel.** Run each group as a read-only subagent, all at once, using the strongest model you have (for example Opus in Claude Code). If your tool has no subagents, run the groups one after another yourself, keeping each pass to its own lanes.
   - *Claude Code:* one `Agent` call per group, `subagent_type: general-purpose`, `model` set to the strongest available (e.g. `opus`), `run_in_background: true`, all in one message.
   - *Codex, Copilot and others:* use their subagent or parallel-task feature if available; otherwise run sequentially.

   Each prompt contains:
   - **Shared context** (identical for all): repo path, branch, the exact diff command, "read the full changed files for context", the PR title and template sections, architecture notes, anything reverted or out of scope, and "`make check` passes; do not report what it enforces."
   - **Each of the group's lanes, with questions** specific to this change.
   - **Read-only mandate:** no edits, no git writes, no installs.
   - **Output contract:** `[severity: blocker/high/medium/low/nit] — finding — file:line — why it matters — recommendation`. File:line evidence required. "Say plainly if a sub-area is clean. Do NOT manufacture findings."

4. **Synthesize, don't dump.**
   - Dedupe across lanes, keeping the best-explained version.
   - Re-rank globally by severity and confidence. Resolve conflicts between lanes (for example "over-engineered" vs "required by the boundary rules") and state the resolution.
   - Group as **fix now** (blocker/high, or cheap and valuable), **decision needed** (trade-offs only the user can call), **defer** (with where it belongs: a later phase or a follow-up).
   - Report clean lanes too; they are a confidence signal.
   - Check every recommended fix against the `AGENTS.md` Code rules before presenting it. Drop or rewrite any that would add a restating comment, docstring or description, or restate a standard.

5. **Present and wait.** Give the action set and a recommendation. Do not edit until the user says so. When fixing, `make check` must pass before claiming done, and every comment, docstring and doc line the fixes added (`git diff` them) is re-checked against the Code rules. Never commit or push without explicit permission.

## Lane catalog

- **Correctness & failure paths:** logic bugs, boundary values, async pitfalls (blocking calls in async code, shared state across requests), exception paths (swallowed, wrong HTTP status, leaked internals), model-unavailable handling, resource cleanup.
- **Security & sandbox isolation:** the boundaries in `AGENTS.md` and `docs/architecture/overview.md`. The control plane provisions Kubernetes resources but never execs into sandboxes or reads project files; the runtime execs only into its own project's sandboxes; sandboxes get no network, no secrets (no service-account token) and no route to the runtime, control plane or LLM gateway; the git sync job treats the workspace as untrusted. Also: secrets or keys in code, logs, traces, errors or API responses; endpoints without auth that shouldn't be; anything that lets an agent affect the host or another project.
- **Architecture boundaries (always):** does the change respect component responsibilities and talk only through defined interfaces (runtime → control plane → sandbox)? Is the runtime still self-contained, so moving it into its own container stays packaging work? Does a new boundary need a new import-linter contract in `pyproject.toml`, or for `apps/web` an `import-x/no-restricted-paths` zone in `eslint.config.ts`? Does the web UI reach anything beyond the control plane's `/api/v1` and `/runtime/*`?
- **PR completeness:** map the PR title and each item under Changes to code: DONE / PARTIAL / MISSING with file:line. Flag Checks boxes ticked without evidence.
- **Simplification & library-first:** KISS and YAGNI. Hand-written code for a non-core problem a maintained library already solves; abstractions with one caller; speculative generality; config or code added "for later". Propose the simpler alternative and the trade-off.
- **Weak-model robustness:** does the code assume a strong model? Check reliance on perfect tool calls or JSON, context-window size, reasoning models spending `max_tokens` on thinking, retry and validation behavior, and model names hard-coded instead of chosen by role in config.
- **Performance & cost:** extra model requests or tokens, load on the shared local model (concurrency, memory), sync work on hot paths, and CI minutes.
- **Tests:** are new behaviors covered, and would the tests fail if the feature broke? Do they use fakes (PydanticAI `FunctionModel`, dependency overrides, MSW handlers in `apps/web`) and need no network? What is the cheapest high-value test to add?
- **API contract & docs:** the API follows HTTP and OpenAPI standards (RFC 9110, RFC 9457) plus our conventions in `docs/architecture/api.md` and `apps/control_plane/AGENTS.md`. Flag deviations, and check what the docs test can't see:
  - every status a handler can actually raise is in its `responses` and has a test; nothing documented that can't happen;
  - descriptions are concise but semantically complete for readers who never see the code (meaning, format, constraints, ordering, null cases), never tautological. Behaviour a cited standard or common convention already defines (HTTP semantics, problem details, `X-Request-ID`) is not restated; only our own choices are documented;
  - one example per model (via `model_config`), repeated fields shared as `Annotated` types so each description is written once;
  - unbuilt endpoints `raise NotImplementedError`; once a router has a real endpoint, 501 is declared on its remaining stubs, not the router.
  Also check `AGENTS.md`, README and docs for drift from what the code now does.
- **Naming & clarity (always):** do names say what things are and do, match sibling code, and avoid stale or misleading meanings? Flag names that leak one component's internals into another, unexplained abbreviations, and vague names in non-trivial scope. A misleading name is a correctness hazard, not a nit.
- **Naming improvement (opt-in):** propose renames instead of flagging. Output `current_name` → `suggested_name` — file:line — one-line rationale. Suggest only; never rename in place.
- **House rules (always):** the root and folder `AGENTS.md` rules. Prefer maintained libraries over custom code. Install nothing outside the project. Stack choices (PydanticAI for agents, the Pydantic AI Harness for their capabilities, a SQLite events table for the work graph, OpenSandbox for the sandbox service, StrictDoc for requirements docs, AG-UI for streamed events, pydantic-evals for model evals, plain Python for the supervisor, SQLite per project runtime, Postgres for the control plane, SQLAlchemy + Alembic for its schema; for the web UI MUI, Tailwind for layout, TanStack Router and Query, and the Orval-generated client). PR template filled in. A violation is a real defect. Comment and docstring rules, which ruff can't judge:
  - a comment or docstring exists only for a non-obvious business rule, an architectural constraint or invariant (incl. ordering dependencies), a concurrency or transaction guarantee, security-sensitive logic, a workaround for an external dependency, a non-obvious performance choice, or a magic value; flag any that restates names, types, signatures or what the code plainly does. Suggest a missing one only where a category applies and no test already guards the behaviour, and give its exact text, which must itself pass these rules;
  - comments, docstrings and API descriptions never reference other functions, endpoints or files;
  - no inline suppressions (`# noqa`, `# type: ignore`, `eslint-disable`, `@ts-expect-error`, allowlist pragmas): the code satisfies the rule instead (e.g. `model_validate({})` instead of `type: ignore`). The only exception is a temporary one with a TODO linking its ticket; flag any other, and any new ignore in the lint or dependency config added just to pass;
  - explanatory comments are accurate: verify claims about libraries, limits and behaviour against the source;
  - tests label cases with pytest param ids, not comments;
  - generated files (e.g. Alembic migrations) were reviewed: types (timezone-aware timestamps), renames not turned into drop + add, `downgrade` reverses `upgrade`;
  - the `Makefile` stays minimal: a new target only for an operation every developer needs.
- **Traceability & evaluation** (when the change touches runtimes, agents, scoring or benchmarks): is every agent action, decision and model call recorded so a run can be replayed? Is each score traceable to the exact harness version, config and model? Are infrastructure failures kept apart from agent failures?

## Agent prompt template

```
You are a senior reviewer auditing <PR/branch> in the ASF repo at <repo path> (branch `<branch>`). READ-ONLY: no edits, no git writes, no installs.

PR title: <title>. Summary/Reasoning/Changes: <from the PR template>. Architecture notes: <from AGENTS.md>. Out of scope / reverted: <list>.
`make check` passes (lint, format, types, dead code, complexity, duplication, import boundaries, dependencies, vulnerabilities, secrets, tests, coverage). Do not report anything it enforces.

Review the net diff: `git diff origin/main...HEAD`. Read the full changed files for context. Key files: <list>.

YOUR LANES: <lane names for this group>. Answer concretely: <3–6 questions specific to this change>.

Return findings as: [severity blocker/high/medium/low/nit] — finding — file:line — why it matters — recommendation. Cite file:line. Say plainly if a sub-area is clean. Do NOT manufacture findings.
```

The Naming improvement lane uses `current_name` → `suggested_name` — file:line — rationale instead.

## Output format

- A one-line **verdict**: solid / needs work / not ready.
- **`make check` status.**
- **Clean lanes**, one line each, saying what was verified.
- **Findings**, grouped fix now / decision needed / defer, each with severity, file:line and a one-line fix.
- **Naming suggestions** (only if that lane ran), kept separate.
- A **recommended action set**, ending with a question on how to proceed. No raw per-agent dumps.

## Checklist before responding

- [ ] Scope pinned to `origin/main...HEAD`; reverts and merges accounted for
- [ ] `make check` run; reviewers told not to duplicate it
- [ ] PR title and Changes mapped to code
- [ ] 3–5 agents, each covering a distinct group of lanes; no overlap
- [ ] Naming & clarity, Architecture boundaries and House rules included
- [ ] Security & sandbox isolation included if credentials, sandboxes, Kubernetes, model access, logging or the API are touched
- [ ] Every agent read-only, on the strongest model available, run in parallel where the tool allows, with the severity + file:line + no-false-positives contract
- [ ] Findings deduped, re-ranked, conflicts resolved; clean lanes reported
- [ ] Naming improvement only if the user opted in
- [ ] Ended with the action set; no edits, commits or pushes without permission
