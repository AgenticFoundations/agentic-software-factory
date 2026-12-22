---
name: write-requirements
description: Turn what the user wants into a requirements document - prioritised user stories with acceptance scenarios, testable requirements, measurable success criteria and assumptions.
when_to_use: Use when the user describes something new they want built and no requirements document covers it yet.
license: MIT, adapted from GitHub Spec Kit (specify); see LICENSE.txt
---

The requirements document says **what** users need and **why**, never **how** to build it. It is
written for the user and other business readers, not for developers: no languages, frameworks,
databases, APIs or code structure.

## Steps

1. **Find the key ideas** in what the user said: who the users are, what they do, what data is
   involved, and any limits. If you can't tell what a user would do with it at all, ask the user
   to describe one person using it from start to finish before you write anything.
2. **Fill gaps with sensible guesses.** Use the context, the industry's usual practice and common
   patterns, and write each guess under Assumptions. Mark something
   `[NEEDS CLARIFICATION: <specific question>]` only when all of these hold:
   - the choice changes the scope or what users experience;
   - several reasonable answers exist, with different outcomes;
   - no reasonable default exists.

   Use at most 3 markers. Rank them: scope, then security and privacy, then user experience, then
   technical details. Don't ask about things with a usual default, such as how long data is kept,
   normal speed expectations, friendly error messages or ordinary sign-in.
3. **Write the document** in the structure below, at `docs/requirements/<short-name>.sdoc`.
   Leave out an optional section that doesn't apply; never write "N/A".
4. **Check it** against the quality checklist below. Fix every failing item except open
   clarification markers, and check again, at most 3 times. Tell the user about anything still
   failing.
5. **Ask the open questions.** If clarification markers remain, ask the user about them together
   with `ask_user_question`, in plain words, each with 2 to 3 suggested answers and what each means
   for them. Replace each marker with the answer, then check the document again.
6. **Run the StrictDoc check** from `sdoc-requirements` and fix anything it reports.
7. **Report**: the document, the checklist result, and whether anything is still open.

## Structure

The document is a StrictDoc `.sdoc` file. Load the `sdoc-requirements` skill for the syntax, the
ids and the check; `<CODE>` is the document's own id code. This is the layout:

```
[DOCUMENT]
TITLE: <Feature name>
METADATA:
  CREATED: <date>
  STATUS: Draft

[TEXT]
STATEMENT: >>>
**Request**: "<the user's request, in their words>"

Who this is for: <the users>.
<<<

[[SECTION]]
TITLE: User stories

[REQUIREMENT]
UID: <CODE>-US-001
STATUS: Draft
TITLE: <short title> (P1)
STATEMENT: >>>
<The journey in plain language.>
<<<
RATIONALE: >>>
<Why this priority: the value, and why it ranks here.>
<<<
COMMENT: >>>
Independent test: <how this story alone can be shown working, and the value it gives>.
<<<

[REQUIREMENT]
UID: <CODE>-AC-001
STATUS: Draft
TITLE: <short title>
STATEMENT: >>>
Given <starting state>, when <action>, then <outcome>.
<<<
RELATIONS:
- TYPE: Parent
  VALUE: <CODE>-US-001

[[/SECTION]]

[[SECTION]]
TITLE: Edge cases

[REQUIREMENT]
UID: <CODE>-EC-001
STATUS: Draft
TITLE: <short title>
STATEMENT: >>>
When <boundary condition or error>, the system shall <response>.
<<<

[[/SECTION]]

[[SECTION]]
TITLE: Functional requirements

[REQUIREMENT]
UID: <CODE>-FR-001
STATUS: Draft
TITLE: <short title>
STATEMENT: >>>
The system shall <capability>.
<<<
RELATIONS:
- TYPE: Parent
  VALUE: <CODE>-US-001

[[/SECTION]]

[[SECTION]]
TITLE: Key entities

[TEXT]
STATEMENT: >>>
- **<Entity>**: <what it is, its key attributes, how it relates to others>
<<<

[[/SECTION]]

[[SECTION]]
TITLE: Success criteria

[REQUIREMENT]
UID: <CODE>-SC-001
STATUS: Draft
TITLE: <short title>
STATEMENT: >>>
<measurable outcome>
<<<

[[/SECTION]]

[[SECTION]]
TITLE: Assumptions

[TEXT]
STATEMENT: >>>
- <a default you chose, a scope boundary, or something this depends on>
<<<

[[/SECTION]]
```

Leave out the Key entities section when no data is involved.

Order the user stories by importance, with the priority in the title. Each must work on its own:
built alone, it is still something a user would find useful, and it can be tested and shown by
itself. Give each user story one or more acceptance scenarios, each pointing at its story.

Every functional requirement must be testable: a tester can tell whether it passes. Point it at
the user story it serves.

## Success criteria
- **SC-001**: <measurable outcome>

## Assumptions
- <a default you chose, a scope boundary, or something this depends on>
```

Order the user stories by importance. Each must work on its own: built alone, it is still
something a user would find useful, and it can be tested and shown by itself.

Every functional requirement must be testable: a tester can tell whether it passes.

## Success criteria

Each is measurable (time, percentage, count or rate), names no technology, describes the outcome
for users or the business rather than system internals, and can be checked without knowing how
it was built.

- Good: "Users can complete checkout in under 3 minutes", "95% of searches show results in under
  1 second", "Task completion rate improves by 40%".
- Bad: "API response time is under 200ms", "Redis cache hit rate above 80%".

## Quality checklist

Content:
- No implementation details (languages, frameworks, APIs)
- Focused on user value and business needs
- Written for non-technical readers
- Every mandatory section filled in

Completeness:
- No `[NEEDS CLARIFICATION]` markers remain
- Requirements are testable and unambiguous
- Success criteria are measurable and name no technology
- Every user story has acceptance scenarios
- Edge cases are listed
- The scope has clear boundaries
- Dependencies and assumptions are listed

Readiness:
- Every functional requirement has a clear way to tell it is met
- The user stories cover the main flows
