section: Added

- **A handoff that keeps failing its check becomes a "needs you" event.** `validate-handoff.py` takes a
  caller's try count, `--attempt <n>` (counted from 1) with `--max-attempts` (default 3). An invalid handoff
  below the limit exits 1 with its errors, as before: send it back. On the last try it exits 3 (new) with the
  same errors, and with `--events <file> --lane <lane-id>` it appends one `needs-human` event through
  `emit-lane-event.py` (link `handoff-check`, exit 3, the handoff's relative path as the ref), so the lane
  stops and a human is told. The event holds fixed words, the lane and that path, never anything the handoff
  said. A try above the limit, a count that is not 1 to 99, a lane or path that could not be an event (an
  absolute path, a `..`), or an event that cannot be written exits 2, so a confused caller never writes a
  second event; the lane or path is checked before the handoff is read, so a bad one fails on the first try.
  The log line ends `attempt=<n> max=<m>` when `--attempt` is given. Without it nothing changes. The Draft
  stage and the pattern primer say how to count; `lane-contract.md` names the lane's `events.jsonl`, which is
  inside the git-ignored lane folder.
