---
name: debug-failure
description: Find the root cause of a bug, a failing test or a failing check before changing any code, then fix that cause once.
when_to_use: Use when a test or check fails unexpectedly (not a new test you wrote to fail), when something behaves differently from what the requirements say, and before you propose any fix for it.
license: MIT, adapted from superpowers (systematic-debugging); see LICENSE.txt
---

Never fix what you don't understand. A guessed fix hides the bug and usually makes a new one. Go
through these steps in order. Until "Fix it", change code only to look (prints, experiments),
and undo it after.

## 1. Find the cause

1. Read the whole error: the message, every line of the stack trace, the file and line it names.
   It often says exactly what is wrong.
2. Make it happen again with one command. If it doesn't fail every time, collect more output
   (run it a few times, print the values involved) instead of guessing.
3. Look at what changed: `git diff`, `git log -5 --stat`, new dependencies or configuration.
4. Follow the wrong value back: where was it made, what passed it in? Keep going up until you
   find where it first goes wrong. Fix it there, not where it shows.
5. When the failure crosses parts of the system (a script calling a service calling a database),
   print what goes into and comes out of each part once, to see which part breaks.

## 2. Compare with code that works

Find similar code in the project that works. List every difference between it and the broken
code, however small. If you are using a library or a pattern, read its documentation or the
working example in full rather than skimming.

## 3. Test one idea

Write down one cause: "X fails because Y." Make the smallest change that tests it, one thing at a
time. If it isn't the cause, undo the change and form a new idea; never stack a second fix on top
of one that didn't work.

## 4. Fix it

1. Write a test that fails because of the bug, and see it fail (follow `verify-change`).
2. Fix the cause with one change. Nothing else "while you are there".
3. Run the test, then the project's full check: both must pass.

## When three fixes failed

Stop. Three fixes that each failed, or that each broke something new somewhere else, mean the
design is wrong, not the fix. Don't try a fourth: say what you tried and what each showed, and
raise it as a design question.
