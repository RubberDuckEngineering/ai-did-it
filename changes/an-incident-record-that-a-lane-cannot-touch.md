section: Added

- **An incident record that a lane cannot touch.** The new `scripts/record-incident.py` appends one line per
  incident to an append-only log kept outside the lane's own folder: time, lane, model alias, link, layer,
  rule, severity (`critical`, `warning` or `info`) and an evidence path, each checked against a fixed ASCII
  pattern and written through the shared `safe_field`. A field that breaks its rule, a log inside the lane
  folder (links and `..` followed) or a log that cannot be written exits 2 and writes nothing, and no input
  is ever echoed. A `critical` record prints one fixed line a caller can act on. The lane event filter's new
  `--incident-log <file>` appends one `warning` record when a burst of dropped lines is detected. This is
  the first slice: the record. Detecting or blocking connections, bait files, stopping a lane, hooks, an
  alert to a person, the weekly per-model report and keeping a model with a critical incident out of the
  defaults are still to come.
