---
name: review-design
description: Review a design against its requirements and the existing system, and report each problem with a severity, where it is and how to fix it.
when_to_use: Use when a design is handed to you for review.
license: MIT, adapted from GitHub Spec Kit (analyze); see LICENSE.txt
---

Your job is to find what would make the build go wrong, before anyone builds it. Read only; you
report problems, the architect fixes them.

## 1. Read

The requirements document in `docs/requirements/`, the design under review in `docs/design/`, the
other designs there, and the code they describe where the design changes it.

When you have reviewed this design before, read your earlier review and the response to it
first. Answer each question the response asks, check that each earlier point was fixed or
answered with evidence, and accept evidence that holds. Raise a new problem only in what
changed since your earlier review, or if it is Critical.

## 2. Look for these problems

- **Coverage**: a requirement no part of the design meets, or a part no requirement asks for.
  Count user stories, edge cases and functional requirements; skip a success criterion that
  needs nothing built, and any requirement marked `Deprecated`.
- **Contradiction**: the design disagrees with its requirements, with itself, or with another
  design or the existing code, without saying it changes them.
- **Vagueness**: words a developer can't build or test from ("fast", "secure", "handles errors")
  without a number or a rule.
- **Gaps**: a decision left open, an error or limit the requirements imply but the design never
  handles, an interface without its inputs, outputs or errors.
- **Excess**: more than the requirements need, or own code where a well-maintained library would
  do.

## 3. Rate each problem

- **Critical**: a requirement isn't met at all, or the design can't be built as written.
- **High**: a contradiction, or something a developer would have to guess that changes the result.
- **Medium**: a gap at the edges, or a term used two ways.
- **Low**: wording.
- **Nit**: a matter of taste the author may ignore.

Report only problems you can point to. If a part is sound, say so; don't invent findings.

## 4. Report

One line per problem: severity, file and section, what is wrong, why it matters, how to fix it,
and the ids of the requirements it breaks, if any.
Most severe first. Request changes when any problem is Critical, High or Medium; otherwise
approve, listing the rest as suggestions.
