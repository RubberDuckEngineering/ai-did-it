---
name: fan-out-fan-in
family: run-the-work
audience: both
technique: Parallelization
signals: [many-items, long-running]
stations: []
---

# Fan out fan in

## The idea

Run independent work at the same time, then merge the results. The speed-up is real only if the pieces are truly independent and the merge is planned.

## Risk

"Parallel" work collides on shared state, and the merge eats the time saved.

## Guard

- Confirm the pieces share no state, files or ordering.
- Decide how results merge, and who resolves conflicts.
- Cap concurrency to what the shared resource can take (GPU, CI, your review time).

## Signals

- Two parallel pieces quietly touching the same file.
- The merge step becoming the new bottleneck.
- Adding parallel workers while per-worker speed falls.

## Proof

- Was the total faster than doing it in sequence, including the merge?
- Where did parallel pieces collide, and how do you prevent it next time?
- Was the concurrency cap right?

## Fallback

If two pieces collide, run that pair in sequence and keep the rest parallel.

## Skip it when

- The pieces depend on each other's output.
- Merging costs more than the time saved.

## In practice

Ten workers process ten shards in parallel, but all of them write one shared registry file and wait on each other. Fix the shared file first (one file per shard, merged at the end), or the parallelism is only apparent.
