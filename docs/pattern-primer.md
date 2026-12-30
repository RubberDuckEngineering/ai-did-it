# Pattern Primer: Name the Risk Before It Names You

> Name the risk before it names you.

Most stories fail in a way someone has failed before: a step that could not be undone, a hand-off nobody
checked, a goal nobody measured. The **Pattern Primer** reads a story once, at planning time, raises the
risk signals the story gives real evidence for, and hands back at most three **plays** from a small
playbook. Each play names its risk and gives three short lists of checkable bullets: what to set up
**before** the work (the guard), what to watch **during** it (the signals), and what to check **after**
(the proof), plus the fallback when it goes wrong. A story that matches nothing gets `unmatched`, which is a
valid answer and not a failure.

## Where it runs

| Stage | What the primer does there |
|---|---|
| Draft | Runs once for the story (Phase 1). The Before bullets go into the spec's Notes; the After bullets become acceptance rows to verify. The handoff is saved as `specs/<feature>/pattern-primer.json` |
| Investigate | The After bullets are rows of the review checklist. A play whose fallback condition tripped is a finding |
| Tidy | Did a During signal fire? If so, the lesson is recorded as a retro action. If none did, nothing is recorded |

The agent-facing rules are in the pack's
[`pattern-primer.md`](../src/aididit/pack/shared/disciplines/pattern-primer.md); the dispatch map and the
plays are in
[`pattern-primer/`](../src/aididit/pack/shared/disciplines/pattern-primer/INDEX.md).

## The handoff is a checked contract

The primer's output is a handoff, and a handoff is checked by a script before anything uses it:
`validate-handoff.py --contract pattern-primer <handoff.json>`. The contract is
[`contracts/pattern-primer.json`](../src/aididit/pack/contracts/pattern-primer.json): the task, its size, the
signals raised with the task's own words as evidence, up to three plays, up to two runners-up, and the
`unmatched` flag. `unmatched: true` goes with no plays, no signals and no runners-up; `unmatched: false`
needs at least one play; four plays are refused.

**The contract's name.** The story names the contract `pattern-primer.v1`. The validator accepts contract
names of lower-case letters, digits and hyphens, which has no room for a dot, and that pattern is not
widened. The contract is therefore named `pattern-primer` with `version` 1, the way `panel-verdict` is, and
a handoff carries `"contract": "pattern-primer"` and `"version": 1`.

To check lists and nested objects the validator learned a few generic rules (`min_items`, `max_items`,
`items`, `fields` and a contract's `rules` between fields); the panel verdict's checks are unchanged.

## Not built yet

A config switch to run the primer yourself or delegate it to a subagent is not built: Draft runs it inline.

## Extending the playbook

- **Pull, at planning time.** It runs before work starts, never automatically and never mid-flow.
- **Evidence leads.** A signal is raised only when the task gives a quote for it. No evidence, no signal.
- **Priming, not diagnosis.** The output is a handoff of plays, with no verdict on the task.
- **Original words.** The techniques are well-known patterns from published work on agent design; every
  sentence in the playbook is this pack's own wording.
- **Fixed play sections, in order:** The idea, Risk, Guard, Signals, Proof, Fallback, Skip it when, In
  practice. A test rejects any other shape.
- **Checkable bullets.** Every Guard, Signals and Proof bullet is a concrete action, an observable condition
  or a yes/no question. "Be careful" gets cut.
- **Two or three signals per play.** More makes a play match everything and blunts the scoring. Agent plays
  score only when the `agent-design` signal is raised.
- **The index is built from the plays.** After editing a play, run `python -m tests.pack.primer_index` from the
  repository root; a test fails when `INDEX.md` is not what the plays say.
- **No private names.** A play's example is generic: a test fails on a machine path, a ticket key or a
  non-ASCII character in any ported file, and private names are caught by the repository-wide private-term
  scan (`tests/test_no_pii.py`), whose list lives in CI and not in this repository.

A task that raised no signal is a gap in the playbook: note it as a new play or signal.

## Credits

The technique labels follow [Gulli](sources.md#gulli); the signal model, the play structure, the contract and
the stage wiring are this pack's own. The `brief-without-bias` play draws on public writing on context engineering
and anchoring research.
