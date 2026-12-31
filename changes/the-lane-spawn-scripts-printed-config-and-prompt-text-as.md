section: Security

- **The lane spawn scripts printed config and prompt text as they found it, and the two shells disagreed.**
  `spawn-lane.sh` and `spawn-lane.ps1` showed an unreadable config line, a model alias, every value of the
  model map (`DRY-RUN-ENV`) and the prompt of a dry run without any escape, so tag characters, a bidi
  override or a forged line reached whoever reads the output, often a model. All of it is now shown as
  plain ASCII through one rule, written by hand in bash and by code point in PowerShell and pinned by one
  table of rows that both shells must answer with the same bytes: printable ASCII passes except `<`, `>`
  and the backslash, and every other character is `\xNN`, `\uNNNN` or `\UNNNNNNNN`. Only the display is
  escaped; the child gets the real values. PowerShell compared with `-ceq`, `-ccontains` and `-clike`, which
  compare as the culture does and ignore a tag or zero-width character, so `floor` plus one was `floor`;
  every comparison is now ordinal. PowerShell also split a config at a lone CR where bash did not: a config
  with any line break but LF or CRLF is now malformed in both, with a fixed message that echoes none of it.
