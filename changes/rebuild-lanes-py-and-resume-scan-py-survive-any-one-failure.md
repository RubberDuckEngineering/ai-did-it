section: Fixed

- **`rebuild-lanes.py` and `resume-scan.py` survive any one failure.** Only `git fetch` was guarded against a
  timeout in `rebuild-lanes.py`, so any later git call that did not answer raised `TimeoutExpired` out of the
  run with a traceback. Every git call now goes through one wrapper: a call for one branch (`diff`, `show`, the
  commit lookup) prints `SKIPPED <branch> call=<name> [lane=<id>] reason=git-timeout`, the branch is left
  alone, the others are listed and rebuilt, and the exit code is 1; a call no listing can start without
  (`rev-parse`, `for-each-ref`) prints `STOP git-timeout call=<name>` and exits 3 with nothing listed or
  written. The call is a fixed word, never an argument. In `resume-scan.py` only a ledger that was not UTF-8
  was reported: a ledger that is a folder, has no read permission, is a link that loops or fails to read for
  any other reason (`OSError`) now prints `UNREADABLE <lane> ledger.md reason=<ExceptionClass>`, the class name
  only (never what the exception said, which can hold a path or part of the file), and the scan goes on with
  the other lanes. The exit codes are the ones the docs already state.
