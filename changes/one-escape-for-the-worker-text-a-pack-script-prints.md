section: Fixed

- **One escape for the worker text a pack script prints.** `peek-lane.py` and `validate-handoff.py` each kept
  a hand-written copy of the escape in `push-branch.py` (control, format, unassigned, private use, surrogate,
  line and paragraph separators, every space but the plain one, `<`, `>`, backslash, the angle-bracket
  look-alikes and the characters that draw nothing), and the copies had drifted: `peek-lane.py` did not
  escape U+180F, the last Mongolian free variation selector. Both now load the one `neutralise` from
  `push-branch.py`, as `set-aside.py`, `resume-scan.py` and `rebuild-lanes.py` already did, so the rule is
  written once. The only character newly escaped anywhere is U+180F in `peek-lane.py`; every other output is
  byte for byte what it was. One table (`tests/pack/test_shared_escape.py`) runs every escaped class over all
  six scripts, and a guard (`tests/pack/test_shared_escape_guard.py`) fails when a script keeps a copy of its
  own, drops its calls to the helper, or is added without saying whether it prints worker text.
