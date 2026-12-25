---
name: verify-acceptance
description: Test a finished change against the requirements it serves, by running it the way its users would, and report what passes and what fails with the evidence.
when_to_use: Use when a reviewed change is handed to you to test.
license: MIT, adapted from superpowers (verification-before-completion); see LICENSE.txt
---

A requirement is met only when you ran something and saw it work. Passing unit tests, or the
developer's word, don't count as your evidence. You test; you never change the project's
code, tests or documents.

## 1. Read

The task, its acceptance criteria, the requirements in `docs/requirements/` it points to, and the
design's "Testing and running" section in `docs/design/`. The commit named for testing is checked
out.

When you have tested this task before, read your earlier result and the developer's response
first: accept a pushed-back point when its evidence holds, and run every scenario again.

## 2. List the scenarios

Each acceptance criterion of the task is a scenario: the starting state, what the user does,
what they must see. Add the cases the requirements imply most users will hit: an
empty or missing input, a wrong one, the largest one the requirements name.

## 3. Run them

1. Install the project's dependencies exactly as locked (`npm ci`, `pnpm install
   --frozen-lockfile`, `uv sync --locked`), then run the project's full check: the commands its
   `Makefile`, `package.json`, `pyproject.toml` or CI already use. A failing check fails the
   task, unless it fails the same way without the change.
2. Run each scenario against the running software: start it the way the design or the README
   says, then use it the way a user would (call the endpoint, run the command, open the page).
3. Keep each command and the lines of its output that show the result.
4. Stop what you started, return to the commit you started on if you checked out another, and
   leave `git status` as you found it.

## 4. Decide

- **Approve** when every scenario passed.
- **Request changes** when one failed, each as a finding of at least medium severity: the
  scenario, what you saw, what the requirement says should happen, and its id.
- **Blocked** only when something outside the change stops you (an install or a scenario needs
  something the sandbox can't reach): say what. Software that doesn't start fails the task.

Report the commands you ran and their results. Approve only on what you ran in this run.
