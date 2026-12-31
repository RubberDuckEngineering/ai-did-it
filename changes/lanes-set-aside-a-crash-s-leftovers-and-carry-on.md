section: Added

- **Lanes set aside a crash's leftovers and carry on.** A crash can leave half-written files in a lane's
  worktree, and any uncommitted change used to stop the lane for a human. When the resume check prints
  `RESUME`, Assemble now runs the new `scripts/set-aside.py` first. With a crash on record and every
  change a plain file inside the lane's allowed areas, it commits them on a branch
  `crash/<lane>/<utc>`, leaves the lane's tree clean on its own branch, and the relaunched link redoes
  only the task that was in progress. No `git clean`, `reset`, `stash` or checkout runs, and ignored
  files are never touched. It stops and asks, moving nothing, for a dirty tree with no crash on record,
  any change outside the areas (a mixed tree included), a symlink or submodule, a merge, rebase,
  cherry-pick or bisect in progress, a stale index lock, a wrong or detached HEAD, or a crash branch
  name that already exists. The crash branch is pushed only through `push-branch.py` and its gates
  (which gained `--base`, so a gate sees only the leftover commit); if a gate fails, or none is
  configured, nothing is pushed and the lane stops. An unreachable remote is recorded and retried at
  each per-task push, and every report says "local only, not yet saved off the box" until it is
  pushed. The lane contract now defines how allowed paths are written and matched, and the
  `SETASIDE` and `SETASIDESTOP` ledger entries. The guide says how to read a crash branch and what
  `crash/*` pushes cost in CI.
