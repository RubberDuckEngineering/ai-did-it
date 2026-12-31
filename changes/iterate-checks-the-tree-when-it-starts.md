section: Added

- **Iterate checks the tree when it starts.** Run by hand, Iterate used to start on a tree with uncommitted
  changes and carry them into the next task commit without telling anyone, so crash leftovers, or a
  person's unrelated edits, ended up in a task commit. Step 0 of Iterate now runs `scripts/set-aside.py`
  first, before the `START` entry and before the first push. A clean tree changes nothing. With a crash
  on record the leftovers are set aside and Iterate starts clean. With no crash on record it stops and
  asks, and `set-aside.py` now lists the changed paths with git's status codes on every stop it makes on
  a dirty tree (never a file's contents) instead of only the reason. The lane contract names the one
  exception to "`START` is the first action": a `START` written before the check would make the crash it
  looks for read as cut off twice.
