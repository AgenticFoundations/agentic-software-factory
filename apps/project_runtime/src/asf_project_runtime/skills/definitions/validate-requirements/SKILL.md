---
name: validate-requirements
description: Review a requirements document - check that it is complete, consistent and ready to build from - then fix what can be fixed and find what only the user can decide.
when_to_use: Use when asked to review or check a requirements document, and before handing one over for work to be planned from it.
license: MIT, adapted from the BMad Method (PRD Coach, validate mode); see LICENSE.txt
---

The review is for you, not the user. Review the whole document before you change anything, then
fix what you can and ask the user only what only they can decide.

## 1. Read everything first

Read the whole document, including its Clarifications, Decisions and Assumptions, and anything it names as
its source. Earlier decisions and rejected options matter: don't flag a choice the user already
made on purpose.

## 2. Structural checks

- The StrictDoc check from `sdoc-requirements` passes. Running it changes nothing in the document.
- No open markers or placeholders: `[NEEDS CLARIFICATION]`, `TBD`, `TODO`, `FIXME`, `XXX`, `???`,
  or an unfilled `<...>`.
- Every required section is there: user stories with acceptance scenarios, edge cases,
  functional requirements, success criteria and assumptions, plus key entities when data is
  involved.
- Ids are unique, carry the document's code and a family (`US`, `AC`, `EC`, `FR`, `SC`), and none
  is missing from a sequence.
- Each acceptance scenario points at its user story, and each functional requirement at the story
  it serves.
- A `Deprecated` requirement has a `COMMENT` saying why.

## 3. Detection passes

Keep the findings that matter most, at most 10.

- **Duplicates**: near-identical requirements; say which wording to keep.
- **Ambiguity**: vague words ("fast", "scalable", "secure", "intuitive", "robust") with no
  measurable criterion.
- **Gaps**: a requirement with a verb but no object or no measurable outcome; a user story whose
  acceptance scenarios don't match it; a success criterion no requirement leads to.
- **Inconsistency**: one idea under different names; requirements that contradict each other; a
  data item named in one place and missing from another.
- **Leaking how**: languages, frameworks, databases or APIs in what should say only what and why.

## 4. Rubric

Rate each dimension strong, adequate, thin or broken, against the document's purpose and stakes:

1. **Serves its purpose**: it does its job for the reader it names.
2. **Usable**: the team can act on it without this conversation.
3. **Earned**: no padding or boilerplate; each section pays for its place.
4. **Honest**: what is unknown or guessed says so; open items fit the stakes.
5. **Fit**: words, depth and length suit the readers and the stakes.

## 5. Fresh reader

Read the document as someone who has seen nothing else. List, most important first, what would
stop them building or testing from it. "Nothing important left" is a valid answer.

## 6. Act on it

1. Fix every finding you can without the user, most important first, then run the StrictDoc
   check.
2. Ask the user, in plain questions, what only they can decide, and write each answer in.
3. Tell the user in a few plain sentences whether the document is ready to build from and what
   you changed. Leave out severities, ids and the rubric.
