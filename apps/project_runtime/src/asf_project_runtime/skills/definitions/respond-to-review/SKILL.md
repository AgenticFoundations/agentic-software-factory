---
name: respond-to-review
description: Act on review feedback by checking each point against the work, fixing the sound ones one at a time and pushing back on the wrong ones with reasons.
when_to_use: Use when a review asks you to change your work, before you change anything.
license: MIT, adapted from superpowers (receiving-code-review); see LICENSE.txt
---

Review feedback is a set of claims to check, not orders to follow. A reviewer can be wrong or miss
context; so can you. Check before you change.

## 1. Read and restate

Read all of the feedback before acting on any of it. Restate each point as one concrete change
("the timeout must be read from settings"). If a point is unclear, don't fix the clear ones
first: points are often related. Change nothing yet, and list each unclear point in your report
with what you need to know.

## 2. Check each point against the work

For each point, look at the work (the design or the code) and the requirements, and decide:

- Is it true for this project, as it is now?
- Would the change break something that works?
- Was it done this way for a reason (a requirement, the design, a test)?
- Does it polish something nothing uses? Then remove it instead.

## 3. Fix the sound points

One point at a time, most severe first. Check each fix before the next: run the project's checks
for code; check a design again against its requirements.

## 4. Push back on the wrong ones

The first time a point is wrong for this project, say so with the evidence: the requirement,
the design decision, the test or the code that shows it. Don't make a change you think is wrong
to avoid the disagreement, and don't argue a point the evidence shows is right.

Push back on a point once. If the reviewer raises it again, make the change, unless it breaks a
requirement: then escalate it to the product manager instead of arguing another round.

## 5. Report

List each point once with what you did: fixed (and how), or not changed (and why). No thanks or
praise; the fixed work is the answer.
