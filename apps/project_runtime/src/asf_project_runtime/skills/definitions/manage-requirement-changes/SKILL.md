---
name: manage-requirement-changes
description: Change an existing requirements document when the user wants something different - find what the change affects, settle conflicts with earlier decisions first, edit only what the change needs, keep ids stable and record the decision.
when_to_use: Use when the user asks to add, change or drop something that an existing requirements document already covers.
license: MIT, adapted from the BMad Method (PRD Coach, update mode; Product Owner, replanning); see LICENSE.txt
---

A change should move the document exactly as far as the user's change and no further. Edits that
drift past what was asked lose decisions the user already made.

## 1. Read everything first

Read the whole document, including its Clarifications, Assumptions and earlier decision notes.

## 2. Map what the change touches

List the user stories, requirements, success criteria, entities and assumptions the change
affects, and any work already planned or built from them.

If the change overturns the document's core purpose or most of its scope, say so and offer to
write a new requirements document instead of patching this one.

## 3. Settle conflicts before editing

If the change contradicts an earlier decision, say which one and ask the user with
`ask_user_question` which should stand, before you edit anything. Never quietly overwrite a
decision the user made.

## 4. Edit only what the change needs

- Change the affected statements in place. When a statement no longer holds, replace it; leave
  nothing that contradicts the change.
- Keep ids stable. Never renumber. A new requirement takes the next free id in its family, with the document's code. A
  dropped requirement stays in the document with `STATUS: Deprecated` and a `COMMENT` saying when
  and why, naming the id that replaces it if there is one, so its id is never reused. Load
  `sdoc-requirements` for the syntax.
- Keep the other sections, their order and their headings as they are.
- For anything new, follow the same rules as the rest of the document: testable requirements,
  measurable success criteria, no technology.

## 5. Check

- The StrictDoc check from `sdoc-requirements` passes.
- No open markers or placeholders left by the edit.
- Nothing contradicts the change.
- Each idea still has one name.
- Each new or changed requirement can be tested.

## 6. Record and report

Add a dated line to the `Decisions` section at the end of the document, creating it the first
time:

```
[[SECTION]]
TITLE: Decisions

[TEXT]
STATEMENT: >>>
- <date>: <what changed> - <why>
<<<

[[/SECTION]]
```

Then tell the user, in plain words: what changed, what was dropped, which planned or finished work
the change affects, and anything still open.
