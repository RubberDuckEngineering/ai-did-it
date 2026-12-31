section: Security

- **A branch name could forge a ledger line.** `push-branch.py` wrote its `--branch` value into the lane
  ledger as given, so a name holding a newline and a `FINISH` entry added a second, forged line, and a
  forged `FINISH` makes the resume scan read a crashed link as finished. No caller in the pack passes
  untrusted text there (`set-aside.py` passes a name it built, Iterate passes none), but the ledger is the
  file the crash recovery trusts. Every value a script writes into a ledger entry now goes through one
  function that keeps only `A-Z a-z 0-9 . _ / + : @ -` and cuts it to 100 characters; `set-aside.py` uses
  the same function, and a control character in a branch name is refused before any git command runs.
