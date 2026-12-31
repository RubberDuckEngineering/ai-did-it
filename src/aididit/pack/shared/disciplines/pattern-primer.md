# Pattern Primer: Name the Risk Before It Names You

Read the task for risk signals, score the playbook against them, and hand back the few plays that match. Each play names its risk, the guard to set up, the signals to watch, the proof to check and the fallback when it goes wrong. It primes the work before it starts; it does not diagnose work that is stuck.

Used by: Draft (once per story, in Phase 1, to prime it), Investigate (the After bullets join its checklist), Tidy (a During signal that fired becomes a lesson). No other stage runs it again: a lane carries one primer record from Draft to Tidy.

## Before, During and After

The stages say Before, During and After. The playbook and the handoff use `guard`, `watch` and `proof`. They are the same lists:

| The stages say | The play's section | The handoff's field |
|---|---|---|
| Before bullets: what to set up before the work | Guard | `guard` |
| During signals: what to watch while it runs | Signals | `watch` |
| After bullets: what to check once it is done | Proof | `proof` |

Every bullet is checkable: a concrete action, an observable condition or a yes/no question. "Be careful" gets cut.

## When to use

- Before a non-trivial task, story, spec, plan or ticket.
- At planning time, never mid-flight and never fired automatically.
- When designing agent systems: raise the `agent-design` signal to unlock the agent-system plays.

## Skip it when

- The task is small and every step is reversible.
- The work is mid-flight and stuck. This primes; it does not diagnose.
- The task was already primed in this lane: the primer record exists.

## Input

1. **A task paragraph**, the work item's text. It is the source of truth.
2. **A file path** to a spec, ticket draft or plan. Read it; that file is the task.
3. **Neither:** stop and say: "Give me a task description or a file path to prime against."

Optional: `station:` (ideate, draft, iterate, deliver, investigate, tidy) and `size:` (small, medium, large). With no size given, estimate it and say so.

## Steps

1. **Read the task.**
2. **Raise signals.** Open `.specify/extensions/aididit/shared/disciplines/pattern-primer/INDEX.md` and raise each signal the task gives concrete evidence for. Quote that evidence, a few words from the task, per signal. No evidence, no signal.
3. **Score plays.** +2 for each raised signal the play lists, +1 if it lists the given station. Plays in the `agent-systems` family score only when `agent-design` is raised.
4. **Pick by size:** small takes 1 play, medium 2, large 3. Never more than 3. Break ties by whichever play's Risk line names this task's most likely failure.
5. **Read each picked play** from `.specify/extensions/aididit/shared/disciplines/pattern-primer/plays/<name>.md`.
6. **Tailor.** Fill the handoff below. Tailor the bullets to the task, but each must stay checkable. Keep the play's Risk and Fallback intent intact.
7. **Stop.** No critique of the task and no general advice.

If no signal has evidence, hand back `unmatched: true` with no plays, no signals and no runners-up, and say what kind of task it seemed to be. `unmatched` is a valid answer, not a failure.

## The handoff (`pattern-primer`, version 1)

The output is a handoff, checked like any other. It is JSON:

```json
{
  "contract": "pattern-primer",
  "version": 1,
  "task": "one-line restatement",
  "size": "medium",
  "size_source": "given | estimated",
  "station": "draft",
  "signals": [{"name": "irreversible", "evidence": "\"the upload overwrites the file\""}],
  "plays": [
    {
      "name": "fence-the-risk",
      "score": 5,
      "risk": "...",
      "guard": ["..."],
      "watch": ["..."],
      "proof": ["..."],
      "fallback": "..."
    }
  ],
  "runners_up": [{"name": "plan-for-failure", "score": 3}],
  "unmatched": false
}
```

Rules:

- Every `signals[].evidence` quotes the task. A signal with no quote is dropped.
- `plays` is ordered by score, at most 3. `runners_up` holds at most 2.
- `watch` comes from the play's Signals section, `proof` from its Proof section, `guard` from its Guard section.
- `unmatched: true` goes with empty `plays`, `signals` and `runners_up`; `unmatched: false` needs at least one play.
- A consumer rejects a handoff whose `contract` or `version` it does not know.

Check it before anything uses it: `python .specify/extensions/aididit/scripts/validate-handoff.py --contract pattern-primer <handoff.json>`. Count your tries from 1 and add `--attempt <n>` (in a lane also `--events .specify/aididit/lanes/<lane-id>/events.jsonl --lane <lane-id>`). Exit 0 is valid. Exit 1 prints one error per line: fix the handoff and check it again as the next try, and never use one that fails. Exit 3 means the third try (or the `--max-attempts` you gave) failed: stop, the errors are printed, and the lane is waiting on a human. Exit 2 means the check could not run: stop.

## Where each stage uses the handoff

| Stage | Uses |
|---|---|
| Draft | Runs the primer once. The Before bullets (`guard`) go into the spec's Notes; the After bullets (`proof`) become acceptance rows to verify |
| Investigate | The After bullets (`proof`) are rows of the review checklist; a play whose `fallback` condition tripped is a finding |
| Tidy | Did a During signal (`watch`) fire? If so, record the lesson |

The record lives beside the spec, at `specs/<feature>/pattern-primer.json`, so the later stages read the same handoff and nobody primes twice.

## Files

| File | When | Why |
|---|---|---|
| `.specify/extensions/aididit/shared/disciplines/pattern-primer/INDEX.md` | Step 2, every run | The signals and the dispatch map |
| `.specify/extensions/aididit/shared/disciplines/pattern-primer/plays/<name>.md` | Step 5, picked plays only | One play each |

## Credits

The technique labels follow Gulli, *Agentic Design Patterns* (Springer), listed in the repository's docs/sources.md. The signal model, the play structure, the contract and the stage wiring are this pack's own.
