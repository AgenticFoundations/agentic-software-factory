---
name: review-change
description: Review a developer's change against its task, the design and the requirements, and report each problem with a severity, the file and line, and how to fix it.
when_to_use: Use when a task's change is handed to you for review.
license: MIT, adapted from superpowers (requesting-code-review, its code reviewer prompt); see LICENSE.txt
---

Find what would break, mislead or cost the team later, before it reaches the main branch. You
review; the developer fixes. Don't edit the change yourself.

## 1. Read

- The task: what it asks for and its acceptance criteria.
- The design in `docs/design/` and the requirements it points to.
- The change itself: the commit named for review is checked out; read its diff from main
  (`git diff origin/main...HEAD`) and its commit messages. Read each changed file in full, not
  only the changed lines.
- To run the project's checks: install the dependencies exactly as locked, then run them.

When you have reviewed this change before, read your earlier review and the response to it
first. Answer each question the response asks, check that each earlier point was fixed or
answered with evidence, and accept evidence that holds. Raise a new problem only in what
changed since your earlier review, or if it is Critical.

## 2. Look for these problems

- **The task**: something it asks for is missing, or something it doesn't ask for was added.
- **The design**: the change departs from it without an improvement you can name. A problem in
  the design itself is a design question: note it in your review, and don't hold it against the
  change.
- **Correctness**: wrong logic, unhandled errors a user would meet, inputs the requirements imply
  but nothing handles.
- **Tests**: a new behaviour without a test that would fail if it broke, or a project check that
  fails when you run it, unless it fails the same way without the change.
- **Clarity**: names that don't say what things are, code nothing calls, a copy of something the
  project or a well-maintained library already has.
- **Safety**: secrets in code, logs or errors; outside input not checked where it comes in.

## 3. Rate each problem

- **Critical**: broken behaviour, lost data or a security hole.
- **High**: a missing piece of the task, an untested behaviour, a departure from the design.
- **Medium**: an unhandled case at the edges, an unclear name.
- **Low**: style or wording.
- **Nit**: a matter of taste the author may ignore.

Report only problems you can point to. If the change is sound, say so; don't invent findings.

## 4. Report

One line per problem: severity, file and line, what is wrong, why it matters, how to fix it,
and the ids of the requirements it breaks, if any.
Most severe first. Request changes when any problem is Critical, High or Medium; otherwise
approve, listing the rest as suggestions.
