section: Security

- **A remote branch name, shown by the lane rebuild, could hide or forge text.** `rebuild-lanes.py` printed
  each remote branch name as it came, and git accepts a name holding the Unicode tag characters, a bidi
  override, `<` and `>`, a line separator or a variation selector: anyone who can push could put hidden
  text in front of a reader, and a reader may be a model. Every name the three scripts print that someone
  else chose (a remote branch, an item ref, a lane folder, a refused branch) is now shown through one
  escape: every character that hides, forges a line or passes for a tag becomes `\xNN`, `\uNNNN` or
  `\UNNNNNNNN`, a name is cut at 500 characters, and git is still asked for the real name. A branch name
  holding U+2028 could also be read as two branches, one of them forged; the list now splits on the
  newline only.
