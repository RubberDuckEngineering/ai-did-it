section: Added

- **A lane event can be written and a lane's log can be peeked at without trusting it.** The new
  `scripts/emit-lane-event.py` composes one event in the lane event format (`ts`, `lane`, `link`, `status`,
  `exit`, `ref`), checks it with `filter-lane-events.py`'s own `check_line` so there is one source of truth,
  and appends it; an invalid field exits 2, writes nothing and names only the rule broken. The new
  `scripts/peek-lane.py --log <file> [-n N]` prints the last N lines (1 to 200) of a lane's log between
  `<untrusted-worker-output>` tags. The log cannot forge the wrapper: every `<` and `>` (and the look-alike
  brackets on a short list), the backslash, and every invisible or format character (by Unicode category:
  control, format, tag, zero-width, unassigned, private use, surrogate, separators and every space but the
  plain one) become visible escapes, long lines are cut, and only the last 1 MiB is read. The escapes mark the text as untrusted; they
  do not make the words safe to follow. Left for later: the summary of a lane's state changes, the push to a
  phone, staying idle while lanes are quiet, and the call to the writer from `spawn-lane`.
