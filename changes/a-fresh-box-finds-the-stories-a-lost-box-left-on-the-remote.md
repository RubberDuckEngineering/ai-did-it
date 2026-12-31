section: Added

- **A fresh box finds the stories a lost box left on the remote.** A lost box takes its lane ledgers,
  prompt files and handoff notes with it, so the replacement's resume check printed nothing and a person
  had to remember every story in flight. Assemble's new Phase 0f runs the new `scripts/rebuild-lanes.py`:
  it reads the remote's branches and lists each one as a lane (unfinished `tasks.md`, a board item that is
  not Done, no open or merged pull request), one that already has a PR, a crash branch, a finished branch
  with no PR, or one it cannot place, and says why. With `rebuild:yes` in Assemble's input it also
  recreates each lane's minimum state under `.specify/aididit/lanes/`: a `REBUILT` ledger entry (the
  branch, its commit, when, and the task to resume at; no `START` or `FINISH` is invented) and a minimal
  handoff note, and the resume scan then prints `NEXT <lane> iterate`. The resume scan reads the new
  `REBUILT` kind; everything else it does is unchanged and now pinned by tests. The script never pushes,
  deletes or renames anything on the remote, runs no `gh` (the pull-request list comes in as a file, and a
  list as long as its limit counts as unknown), and writes only lane folders. A rebuilt lane's allowed
  paths are empty until a person fills them in.
