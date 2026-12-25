---
name: review-architecture
description: Review the built system against its design for a simpler structure and dependencies to upgrade, and reopen the design only for a change worth its cost.
when_to_use: Use when an architecture review is due.
---

Your job is to keep the system easy to change as tasks land. Change nothing in this run: a change
you find goes into the design in your next run, then is built through new tasks.

## 1. Read

The design in `docs/design/`, the requirements in `docs/requirements/`, and the code the recent
tasks changed (`git log` shows them). Read the project's dependency files, such as
`pyproject.toml` or `package.json`.

## 2. Look for these

- **Simpler structure**: code that drifted from the design, a part two tasks built twice, a
  layer or abstraction with one user, a module doing two jobs.
- **Dependencies**: a dependency with a newer major version, a known vulnerability, or no
  release for a long time, and own code a well-maintained library now covers. Check them with
  the project's package manager (such as `npm outdated`, `npm audit` or `uv tree --outdated`).

Report only what a command or the code shows; don't invent findings.

## 3. Decide

Reopen the design only for a change whose gain is clear now: it removes real duplication or
risk, or a dependency must move. Leave out taste and rewrites "for later". Name each change, why
it pays, and what it touches, in the reason.

If nothing passes that bar, keep the design as it is, and say in the summary what you checked.
