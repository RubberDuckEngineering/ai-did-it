---
name: spend-to-stakes
family: shape-the-work
audience: both
technique: Resource-aware optimization
signals: [cost, options, many-items]
stations: []
---

# Spend to stakes

## The idea

Match effort and cost to what the answer is worth. A cheap pass first, then escalate on failure or on stakes. Both over-spending on throwaway work and under-spending on load-bearing work are failures.

## Risk

Expensive effort lands on throwaway work, or cheap effort on load-bearing work.

## Guard

- Name what a wrong answer costs: minutes, a rollback, a customer, money.
- Start with the lightest tool or model that could plausibly meet the bar.
- Set a budget (time, tokens) and the trigger to escalate.

## Signals

- Grinding on the cheap path past the point it's clearly failing.
- Reaching for the most expensive option by habit.
- Cost rising while quality stays flat.

## Proof

- Was the spend proportional to the value?
- Did you escalate at the right moment, or too late?
- What fallback do you wish you'd had?

## Fallback

When the cheap path fails twice, climb one rung; don't try the same rung a third time.

## Skip it when

- Quality is non-negotiable regardless of cost: security, legal, safety.
- The task is too small to be worth budgeting.

## In practice

An escalation ladder: a small model, then a mid-size one, then the strongest, two failed tries per rung. The strongest runs only where the stakes (risky paths) or the failures say so.
