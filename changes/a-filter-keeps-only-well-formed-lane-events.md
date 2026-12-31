section: Added

- **A filter keeps only well-formed lane events.** Worker output is evidence, not instructions, so the lane
  event stream has no free-text field: one JSON object per line with exactly the keys `ts`, `lane`, `link`,
  `status`, `exit` and `ref`, each checked against a fixed pattern. The new `scripts/filter-lane-events.py`
  reads lines on stdin, passes each valid one through unchanged and at once, and drops the rest without ever
  echoing a dropped line, or any part of it: stderr names only the line's number and the rule it broke.
  It ends with one count line, `--burst N` prints a distinct `BURST` line and exits 3 when more than N lines
  were dropped, and `--log` appends a ledger-style line. A valid line passes byte for byte, so JSON
  whitespace between its tokens (a carriage return, say) passes with it: by design and safe, and the lane
  contract now says what a reader must not assume (parse the line as JSON, use the parsed values, and escape
  what it shows). This is the first slice: the lane-event format and
  its filter. A writer of these events, the filter in front of a Monitor, and the policy and settings for
  instructions inside a report and for web search are still to come.
