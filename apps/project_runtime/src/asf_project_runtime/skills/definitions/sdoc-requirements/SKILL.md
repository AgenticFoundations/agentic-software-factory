---
name: sdoc-requirements
description: How to write requirements in StrictDoc's .sdoc format so they parse - the syntax, field order, ids, statuses and links between requirements - and how to check a file with StrictDoc after every change.
when_to_use: Use whenever you create or edit a .sdoc file.
license: Apache-2.0, adapted from the requirements skill of drone_autonomy_platform; see LICENSE.txt
---

# Requirements in StrictDoc

Requirements documents live in `docs/requirements/*.sdoc`, in StrictDoc's format. StrictDoc is
strict: a file with one syntax mistake doesn't load at all, so check every change (see the end).

## Syntax

- A file starts with `[DOCUMENT]` and a `TITLE:` line.
- Sections are `[[SECTION]]` ... `[[/SECTION]]`, with double brackets. Each opens with a `TITLE:`
  line, and every `[[SECTION]]` needs its own `[[/SECTION]]`. Sections can nest.
- Prose is a `[TEXT]` node with a `STATEMENT: >>>` block.
- Requirements are `[REQUIREMENT]` nodes.
- A field's value on one line: `TITLE: Release unused rooms`. A value over several lines goes
  between `>>>` and `<<<`, each on its own line:

  ```
  STATEMENT: >>>
  The system shall release a booking when nobody checks in within 15 minutes of its start.
  <<<
  ```

- Use one-line values for `UID`, `STATUS`, `TITLE`; use `>>>` blocks for `STATEMENT`,
  `RATIONALE` and `COMMENT`.
- Text inside `>>>` blocks is reStructuredText: put a blank line before a list, and use
  `**bold**`.
- The old `[SECTION]` and `[FREETEXT]` forms are rejected by current StrictDoc.

## Field order

The order matters; StrictDoc rejects any other:

`UID`, `STATUS`, `TITLE`, `STATEMENT`, `RATIONALE`, `COMMENT`, then `RELATIONS` last.

All are optional except that a requirement needs a `STATEMENT` or a `TITLE`; give every
requirement a `UID`, a `STATUS`, a `TITLE` and a `STATEMENT`. `COMMENT` may appear more than once.

## Ids

`<CODE>-<FAMILY>-<nnn>`, such as `CHECKIN-FR-001`. StrictDoc needs every id to be unique across
all the documents in the folder, so each document has its own code: 3 to 12 capital letters taken
from its name, chosen once, never changed, and not used by another document (check with
`grep -h "^UID:" docs/requirements/*.sdoc`). Numbers have three digits and run in order within
each family:

| Family | What it is |
|---|---|
| `US` | User story |
| `AC` | Acceptance scenario of a user story |
| `EC` | Edge case |
| `FR` | Functional requirement |
| `SC` | Success criterion |

**Never reuse or renumber an id.** To pick the next number, list the ones in use:
`grep -h "^UID:" docs/requirements/<file>.sdoc | sort`.

## Status

`Draft` while you and the user are still working it out, `Approved` once the user accepts the
document, and `Deprecated` when it no longer applies. Never delete a requirement that has an id:
set it to `Deprecated` and say why in a `COMMENT`, naming the id that replaces it if there is
one.

## Links

A requirement that comes from another, such as an acceptance scenario from its user story or a
functional requirement from the story it serves, points at its parent:

```
RELATIONS:
- TYPE: Parent
  VALUE: CHECKIN-US-001
```

The parent must exist and have a `UID`. Links never go in a circle.

## Template

```
[REQUIREMENT]
UID: CHECKIN-FR-003
STATUS: Draft
TITLE: Short title in sentence case
STATEMENT: >>>
The system shall <observable behaviour> <with a measurable bound, if it has one>.
<<<
RATIONALE: >>>
Why this exists; what breaks without it.
<<<
RELATIONS:
- TYPE: Parent
  VALUE: CHECKIN-US-001
```

One "shall" per requirement, testable. No "and/or" chains: split it into two requirements.

## Every change ends with a check

```
strictdoc export docs/requirements --output-dir "$(mktemp -d)"
```

It must print `Export completed`. On an error, it names the file and the problem (a wrong field
order, an unclosed section or `>>>` block, a parent that doesn't exist, two requirements with the
same id). Fix it and run the check again.
