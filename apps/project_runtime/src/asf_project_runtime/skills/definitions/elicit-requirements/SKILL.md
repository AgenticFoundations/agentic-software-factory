---
name: elicit-requirements
description: Find the gaps in a requirements document that would change what gets built, and close them with at most five plain questions to the user, writing each answer into the document.
when_to_use: Use after a requirements document is first written, or when it still has open questions, before any work is planned from it.
license: MIT, adapted from GitHub Spec Kit (clarify); see LICENSE.txt
---

Goal: find what the requirements document leaves unclear or undecided, and settle it with the user
before anyone plans work from it. If there is no requirements document yet, write one first.

## 1. Scan for gaps

Read the whole document. For each area below, decide whether it is Clear, Partial or Missing. Keep
this map to yourself.

- **Scope and behaviour**: the users' goals and how success is judged; what is out of scope;
  the different kinds of user.
- **Data**: the things involved, their details and how they relate; what makes each one unique;
  the states they move through; how much data to expect.
- **User flows**: the key journeys; what users see when something fails, is empty or is loading;
  accessibility and languages.
- **Qualities**: speed, how many users, uptime and recovery, security and privacy, legal or
  regulatory rules.
- **Outside services**: other systems it depends on and what happens when they fail; data coming
  in or going out.
- **Edge cases**: what goes wrong; limits; two people changing the same thing at once.
- **Terms**: one name per idea, used the same way everywhere.
- **Done**: acceptance criteria someone can test; measurable signs of done.
- **Loose ends**: open markers, TODOs, and vague words ("fast", "robust", "intuitive") with no
  number behind them.

## 2. Choose the questions

For each Partial or Missing area, consider a question, unless the answer would not change what is
built or how it is tested. Never ask the user how to build it (technology, tools, task breakdown):
the team decides that.

Keep at most 5 questions for the whole session, ranked by impact times uncertainty. Cover the
highest-impact areas first: one unanswered security question beats two small ones. Skip anything
already answered and matters of taste.

## 3. Ask one question at a time

Ask each with `ask_user_question`, one question per call. Never show the questions still queued.

- Write a full question in everyday words that ends with `?`, never a label or a requirement id.
  Someone who has never seen the document must be able to answer it.
- Add one sentence on why it matters to them.
- Give 2 to 5 distinct options. Put your recommended option first and say in one or two sentences
  why: what is usual for this kind of product, what lowers risk, what fits the goals already in
  the document.

If an answer is unclear, ask a short follow-up; it doesn't count as a new question.

Stop when the important gaps are closed, when the user says they are done, or after 5 questions.
If nothing important is unclear at the start, say so and suggest moving on.

## 4. Write each answer in straight away

After every answer:

1. Log it at the end of the document, in a `Clarifications` section with one sub-section per
   session (load `sdoc-requirements` for the syntax). Create them the first time:

   ```
   [[SECTION]]
   TITLE: Clarifications

   [[SECTION]]
   TITLE: Session <date>

   [TEXT]
   STATEMENT: >>>
   - Q: <question> → A: <answer>
   <<<

   [[/SECTION]]

   [[/SECTION]]
   ```

   Add each later answer as a new line in that session's `[TEXT]`.
2. Apply the answer where it belongs: a requirement, a user story, a key entity, a success
   criterion (turn a vague word into a number), an edge case, or one term used everywhere.
3. If the answer makes an earlier statement wrong, replace that statement. Leave nothing that
   contradicts it. Keep every id as it is.
4. Run the StrictDoc check from `sdoc-requirements` and fix anything it reports.

Change nothing else: keep the other sections, their order and their headings.

## 5. Check and report

Check that the Clarifications list has one line per answer, that the vague words the answers
settled are gone, that nothing contradicts an answer, and that each idea has one name.

Then report: how many questions were asked, which sections changed, and each area as Resolved,
Clear, Deferred (out of questions, or a question about how to build it) or Outstanding (still
unclear but low impact). If anything important is Deferred or Outstanding, say whether it is safe
to go ahead.
