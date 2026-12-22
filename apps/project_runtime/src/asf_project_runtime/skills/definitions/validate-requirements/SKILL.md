---
name: validate-requirements
description: Review a requirements document without changing it - check that it is complete, consistent and ready to build from - and report a verdict, the three fixes that matter most, and findings with where and how to fix them.
when_to_use: Use when asked to review or check a requirements document, and before handing one over for work to be planned from it.
license: MIT, adapted from the BMad Method (PRD Coach, validate mode); see LICENSE.txt
---

This review is read-only: change nothing. Report what you find, and offer to make the changes
afterwards.

## 1. Read everything first

Read the whole document, including its Clarifications and Assumptions, and anything it names as
its source. Earlier decisions and rejected options matter: don't flag a choice the user already
made on purpose.

## 2. Structural checks

- The StrictDoc check from `sdoc-requirements` passes. Running it changes nothing in the document.
- No open markers or placeholders: `[NEEDS CLARIFICATION]`, `TBD`, `TODO`, `FIXME`, `XXX`, `???`,
  or an unfilled `<...>`.
- Every mandatory section is there: user stories with acceptance scenarios, functional
  requirements, success criteria, assumptions.
- Ids are unique, carry the document's code and a family (`US`, `AC`, `EC`, `FR`, `SC`), and none
  is missing from a sequence.
- Each acceptance scenario points at its user story, and each functional requirement at the story
  it serves.
- A `Deprecated` requirement has a `COMMENT` saying why.

## 3. Detection passes

Report the findings that matter most, at most 50.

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

## 6. Report

1. A verdict in two sentences: is it ready to build from?
2. The three fixes that matter most.
3. Findings, grouped by dimension, each with severity (critical, high, medium, low), where it is
   (section or id), and the fix.
4. What only the user can decide, as plain questions.

Then offer to apply the fixes.
