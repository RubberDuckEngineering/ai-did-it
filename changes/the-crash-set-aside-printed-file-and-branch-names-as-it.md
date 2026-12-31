section: Security

- **The crash set-aside printed file and branch names as it found them.** `set-aside.py` listed the changed
  files of a crashed lane, the branch HEAD was on and the branch names its ledger holds without any escape,
  so a file named with a newline and `STOP forged-reason` forged a stop line, and tag characters or a bidi
  override reached whoever reads it (often a model). Every such name is now shown through the same
  escape as the other lane scripts, and git is still given the real name. A ledger entry's `key=value` fields
  are read from the start of its line only, so a `branch=...` in free text no longer supplies a field, and
  git's output is read as bytes, so a file name that is not UTF-8 no longer crashes the stop and a carriage
  return in one is no longer turned into a line feed.
