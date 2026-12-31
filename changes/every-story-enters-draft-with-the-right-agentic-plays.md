section: Added

- **Every story enters Draft with the right agentic plays already surfaced.** A new shared discipline, the
  Pattern Primer (`shared/disciplines/pattern-primer.md`, with an index and 22 plays beside it), reads a
  story once at planning time, raises the risk signals the story gives evidence for, and hands back at most
  three plays, or `unmatched`, which is a valid answer. Draft runs it once (Phase 1) and lands each play's
  Before bullets in the spec's Notes; Investigate adds the After bullets to its review checklist; Tidy
  records the lesson when a During signal fired. The handoff is checked by a new contract,
  `contracts/pattern-primer.json`, named `pattern-primer` with `version` 1 (the dotted name `pattern-primer.v1`
  does not fit the validator's contract-name pattern, which is not widened). To check it the validator
  gained list limits, item and field rules and rules between fields; the panel verdict's checks are
  unchanged. A config switch to run the primer yourself or delegate it is not built.
