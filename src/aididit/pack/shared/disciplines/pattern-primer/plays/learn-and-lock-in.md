---
name: learn-and-lock-in
family: keep-context-clean
audience: both
technique: Learning and adaptation
signals: [long-running, broken, many-items]
stations: [tidy]
---

# Learn and lock in

## The idea

Each piece of work teaches something, and most of it evaporates. Pull out the lesson and lock it into something that changes behavior next time: a checklist, a rule, a test, a config. A lesson with no visible change wasn't learned.

## Risk

The same lesson is learned three times and enforced zero times.

## Guard

- Recall what hurt last time on this kind of work. A blank here is itself the lesson: last time's learning was lost.
- Decide where a lesson will land: a rule, a test, a checklist, a contract.
- Time-box the capture to right after the work.

## Signals

- "I've seen this before" without remembering the fix.
- Leaving the identical note on a third PR. Turn it into a lint rule or check.
- Fixing the instance and skipping the class.

## Proof

- Can the lesson fit in a single line? No line means no lesson.
- What changed in a file, a rule or a check because of it?
- Did you record the failure paths, not just the win?

## Fallback

If a lesson can't become a rule yet, log it with a date so the next recurrence finds it.

## Skip it when

- One-off work you'll never repeat.
- The lesson is already enforced by a test.

## In practice

A retrospective must leave a diff: a rule, a contract, a checklist line or a test. "No change" is allowed only with a stated reason.
