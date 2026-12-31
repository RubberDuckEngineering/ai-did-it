section: Added

- **How often each handoff contract's check fails can be read from its log.** `score-handoffs.py --log <file>`
  reads the `HANDOFFCHECK` lines that `validate-handoff.py --log` appends and prints, for each contract and
  version, `checks`, `failed` and `rate`, then one footer line. The rate is per check, retries included, not a
  share of handoffs: the log line holds no lane or handoff, so the script does not guess. Only lines that are
  exactly what the validator writes are counted; any other line that holds the word is counted as malformed
  and never shown, and the rest of a shared ledger is ignored. The whole file is read, the list stops at 500
  pairs (the rest is counted as `overflow`), and everything printed is ASCII. It exits 0 whenever it prints,
  and 2 when it cannot run. The log is not authenticated, and a check that exits 2 writes no line.
