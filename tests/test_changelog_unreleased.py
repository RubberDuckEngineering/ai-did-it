"""Feature: CHANGELOG.md's unreleased part stays empty, so a direct edit fails the normal test job.

An entry goes in its own fragment, `changes/<branch-slug>.md`, and `tools/fold_changelog.py` writes it into
CHANGELOG.md when a release is cut. A pull request that adds an entry under `## [Unreleased]` brings back the
conflict the fragments remove, so it fails here, with the way out in the message.

Acceptance criteria
- Given CHANGELOG.md, when anything but blank lines sits between `## [Unreleased]` and the first release
  heading (a bullet, a section heading, a paragraph), then this test fails and says to write a fragment.
- Given the fragments in `changes/`, when any is invalid, then this test fails too, naming the file and rule.

What this does not do: it does not tell whether a pull request that changes pack behaviour carries a fragment;
that needs the pull request's diff against its base, so it is a workflow step (a follow-up).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.fold_changelog import read_fragments, unreleased_part

REPO = Path(__file__).resolve().parent.parent
HEAD = "# Changelog\n\n## [Unreleased]\n"
TAIL = "\n## [0.2.4] - 2026-11-12\n\n### Fixed\n\n- **Old.** An entry.\n"
WAY_OUT = "write the entry as changes/<branch-slug>.md instead: see CONTRIBUTING.md"


def entries_under_unreleased(text: str) -> list[str]:
    part = unreleased_part(text)
    assert part is not None, "CHANGELOG.md must hold exactly one `## [Unreleased]` line"
    return [line for line in part if line.strip()]


def test_the_unreleased_part_of_the_real_changelog_is_empty():
    text = (REPO / "CHANGELOG.md").read_bytes().decode("utf-8")

    found = entries_under_unreleased(text)

    assert found == [], f"CHANGELOG.md holds {len(found)} line(s) under [Unreleased]; {WAY_OUT}"


def test_every_fragment_in_the_real_changes_folder_is_valid():
    fragments, errors = read_fragments(REPO / "changes")

    assert errors == [], "\n".join(errors)
    assert len({fragment.name for fragment in fragments}) == len(fragments)


@pytest.mark.parametrize(
    "unreleased",
    [
        "\n",
        "\n\n\n",
        "",
    ],
    ids=["one-blank", "three-blanks", "nothing"],
)
def test_a_changelog_with_nothing_under_unreleased_passes(unreleased):
    assert entries_under_unreleased(HEAD + unreleased + TAIL) == []


@pytest.mark.parametrize(
    "unreleased",
    [
        "\n- **A bullet.** An entry added by hand.\n",
        "\n### Fixed\n\n- **A bullet.** An entry.\n",
        "\n### Added\n",
        "\nA paragraph of release notes.\n",
        "\n  - an indented bullet\n",
        "\n<!-- a comment -->\n",
    ],
    ids=["bullet", "section-and-bullet", "section-heading-only", "paragraph", "indented-bullet", "comment"],
)
def test_anything_under_unreleased_but_blank_lines_fails(unreleased):
    assert entries_under_unreleased(HEAD + unreleased + TAIL) != []


def test_an_entry_under_a_release_heading_is_not_under_unreleased():
    assert entries_under_unreleased(HEAD + "\n" + TAIL) == []


def test_a_changelog_without_exactly_one_unreleased_heading_fails_the_check():
    with pytest.raises(AssertionError, match="exactly one"):
        entries_under_unreleased("# Changelog\n\n## [0.2.4] - 2026-11-12\n")
