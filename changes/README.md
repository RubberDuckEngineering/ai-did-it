One file per changelog entry lives here, named `<branch-slug>.md`. A pull request adds its own file and
never edits `CHANGELOG.md`, so two pull requests cannot conflict in it.

    section: Fixed

    - **Title.** What changed and why it matters. A continuation line is indented two spaces.

The section is one of Added, Changed, Removed, Fixed, Security. The rules, and which changes need a fragment,
are in [CONTRIBUTING.md](../CONTRIBUTING.md#changelog-fragments). `uv run python -m tools.fold_changelog
--check` validates the fragments; at a release `uv run python -m tools.fold_changelog --release X.Y.Z --date
YYYY-MM-DD` folds them into `CHANGELOG.md` and deletes them. This file is not a fragment and stays.
