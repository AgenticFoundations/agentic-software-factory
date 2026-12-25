---
name: verify-change
description: Prove a code change works with checks that pass, using the project's own test and check commands.
when_to_use: Use before you start changing the project's code, and follow it until you report the work done.
license: MIT, adapted from superpowers (test-driven-development, verification-before-completion); see LICENSE.txt
---

A change is done only when a check you ran shows it works. Follow these steps in order.

## 1. Find the project's own checks

Look for the commands the project already uses, in this order:

- `Makefile`: targets such as `check`, `test`, `lint`
- `package.json`: the `scripts` section (`test`, `lint`, `typecheck`)
- `pyproject.toml`: the test runner and linters it configures
- `.github/workflows/`: the commands CI runs
- `README.md` or `CONTRIBUTING.md`

Use those commands as written. Don't invent a check of your own when the project has one.
If the project has no tests yet, add the test runner the design's "Testing and running" section
names, or else the one the project's language usually uses (for example `pytest` for Python,
`vitest` for a Vite project); it counts as part of the change.

## 2. Install what the checks need

If a check fails because a dependency is missing, install the project's dependencies with its
own tool, exactly as locked (`npm ci`, `pnpm install --frozen-lockfile`, `uv sync --locked`),
then run the check again. Change a lockfile only when the
task adds or updates a dependency.

## 3. Write the test first

- For a bug: write a test that fails because of the bug. Run it and see it fail.
- For new behaviour: write a test that describes it. Run it and see it fail.

A test you never saw fail proves nothing. It must fail because the behaviour is missing, not
because of a typo or a missing import. One behaviour per test, named for what it shows, using the
real code rather than stand-ins wherever the real code runs in the sandbox.

## 4. Make the change

Write the least code that makes the test pass, and change only what the task needs. Once the
tests pass, tidy what you wrote (names, repeated code) and run the tests again: they must still
pass. If you wrote code before its test, delete it and write it again from the test.

## 5. Run the checks

1. Run the one test you wrote. It must pass now.
2. Run the project's full check (tests, lint, type check). It must pass.

When a check fails, read its output and fix the cause in the code. Never skip, weaken or delete
a test or a lint rule to make a check pass. If a failure has nothing to do with your change, and
it also fails without your change, leave it and say so.

## 6. Report

Report only from checks run after your last edit: an earlier run, or "it should pass", proves
nothing about the code as it is now. Go through the task's acceptance criteria one by one
and name the check that shows each is met.

Hand the work in with every check you ran and whether it passed, and quote in the summary the
lines of their output that show the result, for example `12 passed in 0.84s`.
