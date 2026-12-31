section: Added

- **A handoff can be checked against a versioned contract, evidence included.** The new
  `scripts/validate-handoff.py --contract panel-verdict <handoff.json>` checks a panel member's verdict
  against `contracts/panel-verdict.json` (version 1): the shape, with `unknown` a valid verdict and
  confidence instead of a forced guess, and the evidence it cites, confirmed by the script and not by a
  model. A cited file must exist under `--root`, a cited test must be defined by that name (the file is
  read with `ast` and never run), and a cited quote must appear in the file once runs of space, tab, CR and
  LF are collapsed (any other separator, such as U+2028 or a no-break space, stays a character), with case
  and typography still matching. Errors print one per line as `<field path>: <reason>`; the exit
  code is 0 valid, 1 invalid, 2 usage; each check logs one line with the contract's name and version. A
  handoff is a worker's text, so a key, a value, a path or a test name is never echoed as written: every
  character that hides, forges a line or passes for a tag is shown as `\xNN`, `\uNNNN` or `\UNNNNNNNN`,
  so an error is always one line of visible text (the checks themselves are unchanged). This is the first
  slice: the retry limit and the "needs you" event, other contracts and evidence kinds, and
  scoring failure rates from the log are still to come.
