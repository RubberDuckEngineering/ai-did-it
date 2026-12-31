section: Added

- **A changelog entry is its own file, so pull requests stop conflicting in `CHANGELOG.md`.** Every pull
  request used to add its entry at the top of the same section, so each merge left the next open pull
  request conflicting in that one file, and GitHub runs no CI on a conflicting pull request. An entry is
  now `changes/<branch-slug>.md` (a `section: Fixed` line, then the entry as it reads in the changelog),
  and a pull request never edits `CHANGELOG.md`. `tools/fold_changelog.py` folds the fragments under a
  release heading in the file's own format (sections in the order Added, Changed, Removed, Fixed,
  Security, entries by file name, so the result does not depend on the order pull requests merged in) and
  deletes them; `--check` writes nothing and says whether there is something to fold. A fragment is
  refused, and nothing written, for an unknown section, an empty entry, a stray file, or text that could add
  a heading, a section, a second entry or an invisible character. `tests/test_changelog_unreleased.py` fails
  a pull request that puts an entry under `## [Unreleased]` or whose fragment is invalid. The 26 entries
  that were under `[Unreleased]` are now fragments, with the same text. Left for later: a workflow step
  that fails a pull request which changes `src/aididit/` and adds no fragment.
