---
name: write-it-down
family: keep-context-clean
audience: both
technique: Memory management
signals: [long-running, broken, unknowns]
stations: [tidy]
---

# Write it down

## The idea

Working memory, yours or a model's context window, is small and leaky. Keep what matters outside your head: decisions, dead ends, open questions. Keep the working context lean and the durable record complete.

## Risk

Decisions and dead ends live only in a session that ends.

## Guard

- Pick where notes live: a file in the repo, the ticket, a log. Not scrollback.
- Decide what's worth keeping: decisions with reasons, ruled-out paths, open questions.
- Separate "needed right now" from "needed later". Only the first belongs in the working context.

## Signals

- Re-trying something you already ruled out, because the dead end wasn't written down.
- The working context bloating with history the current step doesn't need.
- Decisions living only in a chat or an uncommitted comment.

## Proof

- Could someone pick this up cold from what's written?
- Are the dead ends recorded as well as the wins?
- Did anything important live only in a session that ended?

## Fallback

If context is lost, rebuild from the written record and re-verify anything that isn't in it.

## Skip it when

- The task ends within one short sitting and nothing carries forward.

## In practice

A review verdict is written to a committed file before any other work. A verdict that lives only in uncommitted state dies with the worktree.
