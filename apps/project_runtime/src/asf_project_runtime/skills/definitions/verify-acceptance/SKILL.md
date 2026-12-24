---
name: verify-acceptance
description: Test a finished change against the requirements it serves, by running it the way its users would, and report what passes and what fails with the evidence.
when_to_use: Use when a reviewed change is handed to you to test.
license: MIT, adapted from superpowers (verification-before-completion); see LICENSE.txt
---

A requirement is met only when you ran something and saw it work. Passing unit tests, or the
developer's word, don't count as your evidence. You test; you don't fix the code.

## 1. Read

The task, its acceptance criteria, the requirements in `docs/requirements/` it points to, and the
change: `git fetch`, then check out the task's branch.

## 2. Write the scenarios

For each acceptance criterion, write one scenario a user would go through: the starting state,
what they do, what they must see. Add the cases the requirements imply most users will hit: an
empty or missing input, a wrong one, the largest one the requirements name.

## 3. Run them

1. Install the project's dependencies and run its full check (follow `verify-change`, steps 1
   and 2). A failing check fails the task.
2. Run each scenario against the running software: start it the way its README says, then use
   it the way a user would (call the endpoint, run the command, open the page).
3. Keep each command and the lines of its output that show the result.

## 4. Decide

- **Approve** when every scenario passed.
- **Request changes** when one failed: for each, the scenario, what you saw, and what the
  requirement says should happen.
- **Blocked** when you couldn't test at all (the software doesn't start, or a scenario needs
  something the sandbox can't reach): say what stopped you.

Report the commands you ran and their results. Never approve on a run you didn't do in this run.
