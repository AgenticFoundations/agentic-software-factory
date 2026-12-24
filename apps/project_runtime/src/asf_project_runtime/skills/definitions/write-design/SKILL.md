---
name: write-design
description: Turn approved requirements into a design the team builds from - the technical choices with their reasons, the parts and how they connect, and what makes each requirement testable.
when_to_use: Use when approved requirements arrive, and whenever the design must change.
license: MIT, adapted from GitHub Spec Kit (plan and its template); see LICENSE.txt
---

The requirements say what to build and why; the design says how. Write it for a developer who
knows the language but has never seen this project.

## 1. Read

- The requirements document in `docs/requirements/`, in full.
- The design already in `docs/design/`, and the code it describes: a new design extends the
  system that exists; it doesn't start a second one.

## 2. Settle the unknowns

List every question the requirements leave open for the build: languages and libraries, where
data lives, how parts talk, limits on speed or size. For each, decide and record:

- **Decision**: what you chose.
- **Why**: the reason, in one or two sentences.
- **Other options**: what else you considered and why you didn't take it.

Choose the simplest thing that meets the requirements, and well-maintained libraries over code of
your own. A question only the user can answer (what the business needs, not how to build it)
goes back as an escalation; everything else you decide.

## 3. Write the design

One document per feature at `docs/design/<short-name>.md`, named like its requirements document.
Sections:

1. **Summary**: what this builds, in 2 or 3 sentences.
2. **Decisions**: from step 2.
3. **Parts**: each component or module, what it owns, and the files it lives in. Diagrams in
   Mermaid where a picture is clearer than prose.
4. **Data**: what is stored, its fields and their rules.
5. **Interfaces**: what each part offers the others or the outside (endpoints, functions, events),
   with inputs, outputs and errors.
6. **Testing and running**: the test runner, the command that runs all checks, and how to start
   the software, so every task is tested and run the same way.
7. **Requirements**: each requirement's id and the part that meets it, so none is left
   without one. Count user stories, edge cases and functional requirements; skip a success
   criterion that needs nothing built, and any requirement marked `Deprecated`.

When the design already exists, edit only the sections the change touches, and keep the
decisions that aren't in question.

## 4. Check before you hand it over

- Every requirement maps to a part; every part serves a requirement.
- Nothing is marked to be decided later.
- Nothing is built for a need the requirements don't state.
- It agrees with the designs already in `docs/design/`, or says which of them it changes and why.
