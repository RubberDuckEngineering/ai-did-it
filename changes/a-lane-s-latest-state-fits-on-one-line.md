section: Added

- **A lane's latest state fits on one line.** The new `scripts/summarise-lanes.py` reads the lane events
  (`<dir>/<lane>/events.jsonl` for every lane folder, or `--events` files) and prints one ASCII line for each
  lane (`lane=<id> link=<link> status=<status> exit=<n or null> age=<Ns, Nm, Nh or Nd> ref=<name>`) and one
  footer count line, the most urgent lanes first (`--max-lanes`, default 50). It has no rule of its own: a
  line is an event only if `filter-lane-events.py`'s `check_line` says so, and a line that is not one, an
  event that names another lane than its folder and an event dated more than 24 hours ahead (so a forged
  line cannot pin a lane) are dropped and counted, never shown. A lane folder's name goes through the shared
  escape, so a name cannot start a line or a field of its own. The line says what a lane last reported, not
  that it is alive. Left for later: the push to a phone and staying idle while lanes are quiet.
