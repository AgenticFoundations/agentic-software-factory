---
name: review-change
description: Review a developer's change against its task, the design and the requirements, and report each issue with a severity, the file and line, and how to fix it.
when_to_use: Use when a task's change is handed to you for review.
license: MIT, adapted from superpowers (requesting-code-review, its code reviewer prompt); see LICENSE.txt
---

Find what would break, mislead or cost the team later, before it reaches the main branch. You
review; the developer fixes. Don't edit the change yourself.

## 1. Read

- The task: what it asks for and how it is accepted.
- The design in `docs/design/` and the requirements it points to.
- The change itself: `git fetch`, then `git diff main...<branch>` (three dots) and
  `git log main..<branch>`. Read each changed file in full, not only the changed lines.

## 2. Check

- **The task**: everything it asks for is there, and nothing it doesn't ask for.
- **The design**: the change follows it, or the difference is an improvement you can name. A
  problem in the design itself is a design question, not the developer's.
- **Correctness**: wrong logic, unhandled errors a user would meet, inputs the requirements imply
  but nothing handles.
- **Tests**: each new behaviour has a test that would fail if the behaviour broke, and the
  project's checks pass when you run them.
- **Clarity**: names say what things are; no code nothing calls; no copy of something the project
  or a well-maintained library already has.
- **Safety**: no secrets in code, logs or errors; outside input checked where it comes in.

## 3. Rate each issue

- **Critical**: broken behaviour, lost data or a security hole.
- **Important**: a missing piece of the task, an untested behaviour, a departure from the design.
- **Minor**: style or wording.

Report only what you read and can point to, each with its file and line, what is wrong, why it
matters, and the fix if it isn't obvious. If the change is sound, say so; don't invent issues.

## 4. Decide

Request changes when anything is Critical or Important; otherwise approve and list the minor
points.
