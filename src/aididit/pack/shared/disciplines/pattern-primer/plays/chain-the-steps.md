---
name: chain-the-steps
family: run-the-work
audience: both
technique: Prompt chaining
signals: [many-steps, many-items]
stations: [draft, iterate]
---

# Chain the steps

## The idea

Break a big ask into a sequence of small, focused steps where each output feeds the next. Check the hand-off between steps. A chain fails at its weakest link, and links fail quietly.

## Risk

One bad hand-off poisons every step after it.

## Guard

- Split the work into steps that each do one thing with a clear input and output.
- Define what each step must hand to the next, ideally as a structured shape.
- Put a check between steps that catches bad output before it propagates.

## Signals

- A step doing two jobs because splitting felt like overhead.
- Output passing to the next step that's malformed or half-done.
- The chain getting so long that context from step 1 is lost by step 6.

## Proof

- Which link broke most often? Tighten its contract.
- Could two steps merge without losing quality?
- Did errors get caught at the hand-off, or only at the end?

## Fallback

When a link fails its check, re-run that link with the error attached; don't push forward.

## Skip it when

- One focused step does the whole job well.
- The steps are so coupled they can't be checked separately.

## In practice

A release goes from draft notes, to a check against the changelog, to a published post. Each step reads only the step before it, and a small check between steps stops a bad hand-off from travelling on.
