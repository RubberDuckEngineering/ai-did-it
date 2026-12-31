---
name: fence-the-risk
family: prove-the-work
audience: both
technique: Guardrails and safety
signals: [irreversible, delegating]
stations: [deliver]
---

# Fence the risk

## The idea

Before acting on output that could hurt, put layered checks in front of it and shrink what it can touch. No single check is enough. Least privilege limits the blast radius when a check misses.

## Risk

One missed check reaches something you can't undo.

## Guard

- List the failures that would actually hurt: data loss, a leak, a bad merge, an irreversible change.
- Guard each serious one with at least two independent layers.
- Grant the minimum access: files, network, tokens, permissions.
- Write the rollback before you need it.

## Signals

- One check standing alone between the work and the harm.
- Permissions growing "just this once".
- Untrusted input (a web page, a file, a model's output) flowing into an action unchecked.

## Proof

- Did every layer actually run, or was one quietly off?
- Could the change reach anything beyond what you meant it to touch?
- If this ran with nobody watching, would you be comfortable?

## Fallback

When a layer fails open, stop the action and roll back before investigating.

## Skip it when

- The work is contained, reversible and low-stakes.
- You don't know the failure modes yet. Discover them first.

## In practice

A job that deletes stale records runs first on a copy with a dry-run flag, then with a cap on rows per run and a restore point taken first. The credential the job uses cannot change the job's own safeguards.
