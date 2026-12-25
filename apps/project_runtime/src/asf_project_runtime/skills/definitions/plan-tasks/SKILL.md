---
name: plan-tasks
description: Break a finalized design into a short ordered list of tasks, each small enough to build and review on its own and clear enough to build without asking.
when_to_use: Use when a finalized or changed design arrives, and when a finished or blocked task means the plan must change.
license: MIT, adapted from GitHub Spec Kit (tasks) and superpowers (writing-plans); see LICENSE.txt
---

A developer builds each task without having seen the design discussion. A task holds the
decisions the developer can't make alone; the developer makes the rest.

## 1. Read

The design in `docs/design/`, the requirements it points to, and the tasks already on the board:
a change to the design changes the existing tasks; it doesn't duplicate them.

## 2. Cut the tasks

- One task per piece a reviewer could approve or reject on its own. Fold setup, configuration and
  docs into the task that needs them.
- Order them so each builds on finished ones: shared foundations first, then one task per user
  story, in the order of their priority.
- Each task ends with something that runs and is tested.

Assign a blocked task again only once what blocked it has changed (the task itself, or the
design or answer it waited for), and update the task first to say so. Escalate to the product
manager what only the user can decide, or what blocks the work from outside the project, and
drop a task only when no requirement still needs it.

## 3. Write each task

- **Title**: what it delivers, in a few words.
- **What**: the parts of the design it builds, the files it creates or changes, and the names,
  inputs and outputs other tasks rely on.
- **Acceptance criteria**: the checks that prove it, as scenarios a tester can run, each traced
  to a requirement id.

No placeholders ("handle edge cases", "add validation") and no code: name the behaviour and how
it is tested.

## 4. Check the plan

- Every requirement in the design has a task that meets it. Count user stories, edge cases and
  functional requirements; skip a success criterion that needs nothing built, and any
  requirement marked `Deprecated`.
- Names and interfaces used in one task match the task that makes them.
