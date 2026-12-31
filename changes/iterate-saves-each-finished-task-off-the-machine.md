section: Added

- **Iterate saves each finished task off the machine.** Iterate used to push once, at the end (Phase 3),
  so a lost disk lost every committed task, and Draft's spec, plan and tasks too, because nothing before
  Iterate pushed. It now pushes once before the first task and after every task's commit, through the new
  `scripts/push-branch.py`. The script pushes the current branch by name and never anything else: no
  force, no merge, no default branch, no detached HEAD. An unreachable remote is recorded in the lane
  ledger (`PUSHFAIL`) and the lane carries on, because the next push carries every unpushed commit; a
  diverged remote stops the lane and asks. New settings `push.gates`, `push.allow_ungated` and
  `push.gate_timeout_seconds`: the push runs the project's gates first, as argument lists with a
  timeout, and with no gate configured it refuses to push until the project sets one or opts out. On a
  fresh clone Iterate's Step 0 finds the lane's branch on the remote and `scripts/resume-point.py`
  names the first unfinished task from the `[X]` boxes, so a lost machine costs at most one task. The
  guide explains how to work out what a pre-PR push costs in CI minutes. The push has its own timeout
  (`--push-timeout`, 300 s) and every other git call has 30 s, so a stalled network or an SSH prompt
  cannot hold the lane: a push that times out is recorded as transient, any other git call that does
  not answer halts. Git runs with English messages and, unless the caller has chosen how to run ssh,
  with ssh in batch mode. Each gate is told what is about to leave the machine (`AIDIDIT_PUSH_RANGE`,
  and `{range}` in its arguments), so a scanner can check only those commits.
