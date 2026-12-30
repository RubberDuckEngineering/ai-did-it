"""Feature: no commit carries a name or address from the maintainers' private denylist.

A commit's author and committer travel with it forever, outside every file a content scan reads. The
check compares those four fields against a private term list held outside the repo (in CI, an
Actions secret), and it reports a hit by commit and field only: the log of a public repo must not
print the very term it is protecting.

Acceptance criteria
- Given commits whose identities hold no denylist term, when the check runs, then it passes.
- Given a denylist term in any of author name, author email, committer name or committer email, in
  any letter case, when the check runs, then it fails and names the commit and the field.
- Given a hit, when it is reported, then neither the term nor the identity appears in the output.
- Given an empty denylist, when the check runs, then it refuses to pass.
- Given a revision range, when the check runs, then only commits in that range are read.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import tools.check_commit_identity as tool
from tests.tools.git_history import CLEAN, commit, git
from tools.check_commit_identity import Identity, find_leaks, main, read_identities

TERMS = ["zanzibar quokka", "wombat-77"]  # made up; never a real person


@pytest.fixture
def repo(tmp_path) -> Path:
    git(tmp_path, "init", "-q")
    return tmp_path


@pytest.fixture
def denylist(tmp_path) -> Path:
    path = tmp_path.parent / f"{tmp_path.name}-denylist.txt"
    path.write_text("\n".join(TERMS) + "\n\n", encoding="utf-8")
    return path


def test_identities_without_a_denylist_term_pass(repo):
    commit(repo, "feat: one")
    commit(repo, "fix: two")

    assert find_leaks(read_identities(repo, "HEAD"), TERMS) == []


@pytest.mark.parametrize(
    ("field", "author", "committer"),
    [
        ("author name", ("Zanzibar Quokka", CLEAN[1]), CLEAN),
        ("author email", (CLEAN[0], "ZANZIBAR QUOKKA@example.com"), CLEAN),
        ("committer name", CLEAN, ("dev Wombat-77", CLEAN[1])),
        ("committer email", CLEAN, (CLEAN[0], "wombat-77@users.noreply.example.com")),
    ],
)
def test_a_denylist_term_in_any_identity_field_is_a_leak(repo, field, author, committer):
    commit(repo, "feat: clean")
    sha = commit(repo, "fix: leaky", author=author, committer=committer)

    leaks = find_leaks(read_identities(repo, "HEAD"), TERMS)

    assert len(leaks) == 1
    assert leaks[0].startswith(f"{sha[:12]} {field}: denylist line ")


def test_a_leak_names_the_denylist_line_without_echoing_the_term(repo, denylist, capsys):
    commit(repo, "fix: leaky", author=("Wombat-77", CLEAN[1]))

    code = main(["--repo", str(repo), "--denylist", str(denylist), "--range", "HEAD"])
    printed = capsys.readouterr()
    output = (printed.out + printed.err).lower()

    assert code == 1
    assert "denylist line 2" in output
    assert not [term for term in TERMS if term in output]


def test_a_clean_history_passes_through_main(repo, denylist, capsys):
    commit(repo, "feat: clean")

    assert main(["--repo", str(repo), "--denylist", str(denylist), "--range", "HEAD"]) == 0
    assert "1 commit" in capsys.readouterr().out


def test_an_empty_denylist_refuses_to_pass(repo, tmp_path, capsys):
    commit(repo, "feat: clean")
    empty = tmp_path.parent / f"{tmp_path.name}-empty.txt"
    empty.write_text("\n  \n", encoding="utf-8")

    assert main(["--repo", str(repo), "--denylist", str(empty), "--range", "HEAD"]) == 2
    assert "empty" in capsys.readouterr().err


def test_only_commits_in_the_range_are_read(repo):
    commit(repo, "fix: leaky, before the range", author=("Zanzibar Quokka", CLEAN[1]))
    base = commit(repo, "feat: base")
    head = commit(repo, "feat: inside the range")

    identities = read_identities(repo, f"{base}..{head}")

    assert [i.sha for i in identities] == [head]
    assert find_leaks(identities, TERMS) == []


def test_an_identity_holds_all_four_fields(repo):
    commit(repo, "feat: one", author=("A Name", "a@example.com"), committer=("C Name", "c@example.com"))

    (identity,) = read_identities(repo, "HEAD")

    assert identity == Identity(identity.sha, "A Name", "a@example.com", "C Name", "c@example.com")


# -- the log is split on the line feed only, and a record that does not parse is refused ------------------
#
# `git log` ends a record at a line feed. `str.splitlines` also ends a line at U+2028, U+2029, U+0085 and a
# few controls, and git lets a name or an email hold them: one commit became two records of the wrong
# length and the check crashed with a traceback. A name that holds one is one name, and is still checked
# against the denylist; a record that does not hold the expected fields (a name holding the field
# separator) is refused with a fixed message that names its number and nothing of the commit.

LINE_SEPARATOR = chr(0x2028)
FIELD_SEPARATOR = "\x1f"
UNREADABLE = "unreadable commit log: record 2 does not hold the expected fields\n"


def test_a_name_holding_a_line_separator_is_one_name(repo):
    commit(repo, "feat: odd", author=("A" + LINE_SEPARATOR + "B", CLEAN[1]))

    (identity,) = read_identities(repo, "HEAD")

    assert identity.author_name == "A" + LINE_SEPARATOR + "B"


@pytest.mark.parametrize(
    ("author", "term_field"),
    [
        (("Zanzibar" + LINE_SEPARATOR + " Quokka", CLEAN[1]), "author name"),
        ((CLEAN[0], "wombat-77" + LINE_SEPARATOR + "@example.com"), "author email"),
    ],
    ids=["name", "email"],
)
def test_a_line_separator_does_not_hide_a_denylist_term_next_to_it(repo, author, term_field):
    commit(repo, "fix: leaky", author=author)

    leaks = find_leaks(read_identities(repo, "HEAD"), ["zanzibar", "wombat-77"])

    assert len(leaks) == 1 and f" {term_field}: " in leaks[0]


def test_main_reads_a_history_with_line_separators_in_names_and_emails(repo, denylist, capsys):
    commit(repo, "feat: odd", author=("A" + LINE_SEPARATOR + "B", "a" + LINE_SEPARATOR + "b@example.com"))

    assert main(["--repo", str(repo), "--denylist", str(denylist), "--range", "HEAD"]) == 0
    assert "checked 1 commit: 0 identity leak(s)" in capsys.readouterr().out


def test_a_record_with_fewer_fields_is_refused_with_its_number():
    log = (
        f"{'a' * 40}{FIELD_SEPARATOR}A{FIELD_SEPARATOR}a@example.com{FIELD_SEPARATOR}C{FIELD_SEPARATOR}c@x\n"
    )

    with pytest.raises(tool.UnreadableLog) as caught:
        tool.parse_identities(log + f"{'b' * 40}{FIELD_SEPARATOR}A\n")

    assert caught.value.number == 2


def test_a_record_with_more_fields_is_refused_with_its_number():
    record = FIELD_SEPARATOR.join(["a" * 40, "A", "a@example.com", "C", "c@example.com", "extra"])

    with pytest.raises(tool.UnreadableLog) as caught:
        tool.parse_identities(record + "\n")

    assert caught.value.number == 1


def test_ordinary_records_parse_exactly_as_before():
    log = FIELD_SEPARATOR.join(["a" * 40, "A Name", "a@example.com", "C Name", "c@example.com"]) + "\n"

    assert tool.parse_identities(log) == [
        Identity("a" * 40, "A Name", "a@example.com", "C Name", "c@example.com")
    ]
    assert tool.parse_identities("") == []


def test_main_refuses_an_unreadable_log_with_a_fixed_message_and_the_failing_exit(repo, denylist, capsys):
    commit(repo, "feat: odd", author=("A" + FIELD_SEPARATOR + "B", CLEAN[1]))
    commit(repo, "feat: clean")

    code = main(["--repo", str(repo), "--denylist", str(denylist), "--range", "HEAD"])

    printed = capsys.readouterr()
    assert code == 1
    assert printed.out == ""
    assert printed.err == UNREADABLE
