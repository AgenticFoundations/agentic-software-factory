---
name: respond-to-review
description: Act on review feedback by checking each point against the code, fixing the sound ones one at a time and pushing back on the wrong ones with reasons.
when_to_use: Use when a review asks you to change your work, before you change anything.
license: MIT, adapted from superpowers (receiving-code-review); see LICENSE.txt
---

Review feedback is a set of claims to check, not orders to follow. A reviewer can be wrong or miss
context; so can you. Check before you change.

## 1. Read and restate

Read all of the feedback before acting on any of it. Restate each point as one concrete change
("the timeout must be read from settings"). If a point is unclear, don't fix the clear ones
first: points are often related. Ask about the unclear ones in your reply and change nothing yet.

## 2. Check each point against the code

For each point, look at the code and the requirements and decide:

- Is it true for this project, as it is now?
- Would the change break something that works?
- Was the current code written this way for a reason (a requirement, the design, a test)?
- Does it add something nobody uses? Search for callers: if there are none, removing beats
  polishing.

## 3. Fix the sound points

One point at a time, most serious first (anything broken or unsafe, then simple fixes, then the
larger ones). Test each before the next (follow `verify-change`).

## 4. Push back on the wrong ones

When a point is wrong for this project, say so with the evidence: the requirement, the design
decision, the test or the code that shows it. Don't make a change you think is wrong to avoid
the disagreement, and don't argue a point the evidence shows is right.

## 5. Report

List each point once with what you did: fixed (and how), or not changed (and why). No thanks or
praise; the fixed code is the answer.
