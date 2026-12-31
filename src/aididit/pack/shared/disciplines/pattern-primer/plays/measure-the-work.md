---
name: measure-the-work
family: prove-the-work
audience: both
technique: Evaluation and monitoring
signals: [quality-bar, many-items, delegating]
stations: [draft, deliver, investigate]
---

# Measure the work

## The idea

Define "good" as something you can measure repeatedly, then keep measuring. Score both the **outcome** (was the answer right) and the **path** (sensible tool choices, sensible sequence, no circling). A right answer reached by a lucky path won't repeat.

## Risk

"Looks good" stands in for evidence, and the next change quietly regresses.

## Guard

- Write success as a measure, not an adjective.
- Track a hard number (pass rate, cost, latency) alongside a scored rubric.
- Decide where results are logged so next week can compare.

## Signals

- Testing only the happy example.
- A metric you could raise without improving the work.
- Cost or steps climbing while the outcome holds steady. The path is rotting.

## Proof

- Was the check run for real, or skimmed by eye?
- Would you sign off on the path itself, not just the result?
- What new failure should the next evaluation catch?

## Fallback

If a metric can be gamed, pair it with a judged check before trusting it.

## Skip it when

- Plain deterministic logic, where ordinary tests already prove it.
- Throwaway prototypes still finding their shape.

## In practice

Comparing two models on the same stories scores the pass rate and the tokens per finished story and path checks (loops, dead ends, wrong tools). That combination catches a model that passes by burning tokens.
