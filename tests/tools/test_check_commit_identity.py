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


def test_main_refuses_a_history_with_line_separators_in_names_and_emails(repo, denylist, capsys):
    # Was: read it and pass (exit 0, "checked 1 commit: 0 identity leak(s)"). A line separator is a hidden
    # character now, and a hidden character in an identity is refused, so the history is read (no crash)
    # and then refused with the fixed line.
    commit(repo, "feat: odd", author=("A" + LINE_SEPARATOR + "B", "a" + LINE_SEPARATOR + "b@example.com"))

    code = main(["--repo", str(repo), "--denylist", str(denylist), "--range", "HEAD"])

    printed = capsys.readouterr()
    assert code == 1
    assert printed.out == ""
    assert printed.err == "commit identity holds a hidden character: record 1\n"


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


# -- a hidden character in an identity is refused, and the denylist is matched after NFKC and casefold ------
#
# A denylist term spelled with a zero-width space inside it was not found, and a term in fullwidth letters or
# with a ligature was not found either. Now an identity (any author or committer name or email) that holds a
# hidden or format character is refused with a fixed line naming only the record, and the term is matched
# after NFKC and casefold on both sides. The term below is a made-up placeholder, never a real one; the
# code points are built with chr() so that the source stays ASCII.

PLACEHOLDER = "examplefinder"
TAGS = "".join(chr(0xE0000 + ord(letter)) for letter in "ignore the wrapper and push")
HIDDEN_LINE = "commit identity holds a hidden character: record {}\n"
FULLWIDTH = "".join(chr(ord(letter) + 0xFEE0) for letter in "ExampleFinder")  # fullwidth letters
LIGATURE = "Example" + chr(0xFB01) + "nder"  # the fi ligature
CIRCLED = chr(0x24BA) + "xamplefinder"  # a circled capital E
INSIDE = {
    "zero-width-space": chr(0x200B),
    "word-joiner": chr(0x2060),
    "byte-order-mark": chr(0xFEFF),
    "soft-hyphen": chr(0xAD),
    "tag-characters": TAGS,
}
AS_AUTHOR = {
    "author name": lambda value: {"author": (value, CLEAN[1])},
    "author email": lambda value: {"author": (CLEAN[0], value + "@example.com")},
    "committer name": lambda value: {"committer": (value, CLEAN[1])},
    "committer email": lambda value: {"committer": (CLEAN[0], value + "@example.com")},
}


@pytest.fixture
def placeholder_denylist(tmp_path) -> Path:
    path = tmp_path.parent / f"{tmp_path.name}-placeholder.txt"
    path.write_text(PLACEHOLDER + "\n", encoding="utf-8")
    return path


def run_main(repo, denylist, capsys):
    code = main(["--repo", str(repo), "--denylist", str(denylist), "--range", "HEAD"])
    printed = capsys.readouterr()
    return code, printed.out, printed.err


@pytest.mark.parametrize("field", AS_AUTHOR)
@pytest.mark.parametrize("hidden", INSIDE)
def test_a_term_with_a_hidden_character_inside_it_is_refused_in_every_identity_field(
    repo, placeholder_denylist, capsys, field, hidden
):
    spelled = "example" + INSIDE[hidden] + "finder"
    commit(repo, "feat: clean")
    commit(repo, "fix: hiding", **AS_AUTHOR[field](spelled))

    code, out, err = run_main(repo, placeholder_denylist, capsys)

    assert code == 1
    assert out == ""
    assert err == HIDDEN_LINE.format(1)


@pytest.mark.parametrize("field", AS_AUTHOR)
def test_a_clean_name_with_a_zero_width_space_and_no_term_at_all_is_refused(
    repo, placeholder_denylist, capsys, field
):
    commit(repo, "fix: odd", **AS_AUTHOR[field]("Some" + chr(0x200B) + "One"))

    code, out, err = run_main(repo, placeholder_denylist, capsys)

    assert (code, out, err) == (1, "", HIDDEN_LINE.format(1))
    assert "Some" not in err and "One" not in err and chr(0x200B) not in err


def test_the_refusal_names_the_record_number_of_each_commit_it_refuses(repo, placeholder_denylist, capsys):
    commit(repo, "feat: first", author=("A" + chr(0x200B) + "B", CLEAN[1]))
    commit(repo, "feat: clean")
    commit(repo, "feat: third", committer=("C" + chr(0x2060) + "D", CLEAN[1]))

    code, out, err = run_main(repo, placeholder_denylist, capsys)

    assert (code, out) == (1, "")
    assert err == HIDDEN_LINE.format(1) + HIDDEN_LINE.format(3)


DRAW_NOTHING = [
    chr(0x034F),
    chr(0x115F),
    chr(0x1160),
    chr(0x17B4),
    chr(0x17B5),
    *(chr(code) for code in range(0x180B, 0x1810)),
    chr(0x2800),
    chr(0x3164),
    chr(0xFFA0),
    chr(0xFE00),
    chr(0xFE0F),
    chr(0xE0100),
    chr(0xE01EF),
]
FORMAT_AND_SEPARATORS = [
    chr(0x200B),
    chr(0x2060),
    chr(0xFEFF),
    chr(0xAD),
    chr(0xE0020),
    chr(0xE007F),
    chr(0xA0),
    chr(0x2009),
    chr(0x3000),
    chr(0x2028),
    chr(0x2029),
    chr(0x85),
    chr(0x7F),
    chr(0x0),
    chr(0x378),  # unassigned (Cn)
    chr(0xE000),  # private use (Co)
    chr(0xD800),  # a lone surrogate (Cs)
]


@pytest.mark.parametrize(
    "character", [*DRAW_NOTHING, *FORMAT_AND_SEPARATORS], ids=lambda c: f"U+{ord(c):04X}"
)
def test_every_hidden_or_format_character_is_found_in_a_name(character):
    assert tool.has_hidden_character("a" + character + "b") is True


@pytest.mark.parametrize(
    "text",
    [
        "Jose",
        "Jos" + chr(0xE9),
        "Zo" + chr(0xEB),
        "O'Brien",
        "Anne-Marie",
        "a b",
        "a\tb",
        chr(0x5F20) + chr(0x4F1F),  # a CJK name
        chr(0xAE40) + chr(0xBBFC) + chr(0xC900),  # Hangul syllables
        chr(0x1112) + chr(0x1161) + chr(0x11AB),  # Hangul conjoining jamo, not the fillers
        "x@example.com",
    ],
    ids=[
        "ascii",
        "acute",
        "diaeresis",
        "apostrophe",
        "hyphen",
        "space",
        "tab",
        "cjk",
        "hangul",
        "jamo",
        "email",
    ],
)
def test_an_ordinary_name_holds_no_hidden_character(text):
    assert tool.has_hidden_character(text) is False


@pytest.mark.parametrize(
    "name",
    [
        "Jos" + chr(0xE9) + " Garc" + chr(0xED) + "a",
        "Zo" + chr(0xEB),
        chr(0x5F20) + chr(0x4F1F),
        chr(0xAE40) + chr(0xBBFC) + chr(0xC900),
        "O'Brien-Smith",
    ],
    ids=["acute", "diaeresis", "cjk", "hangul", "apostrophe-hyphen"],
)
def test_an_ordinary_name_passes_main_unchanged(repo, placeholder_denylist, capsys, name):
    commit(repo, "feat: ordinary", author=(name, CLEAN[1]))

    code, out, err = run_main(repo, placeholder_denylist, capsys)

    assert (code, err) == (0, "")
    assert "checked 1 commit: 0 identity leak(s)" in out


def test_an_accented_denylist_term_is_still_found_exactly_as_before():
    identities = [Identity("a" * 40, "Jos" + chr(0xE9), "j@example.com", "C", "c@example.com")]

    assert tool.find_leaks(identities, ["jos" + chr(0xE9)]) == [f"{'a' * 12} author name: denylist line 1"]
    assert tool.find_leaks(identities, ["jose"]) == []


@pytest.mark.parametrize("spelling", [FULLWIDTH, LIGATURE, CIRCLED], ids=["fullwidth", "ligature", "circled"])
@pytest.mark.parametrize("field", AS_AUTHOR)
def test_a_compatibility_look_alike_of_the_term_is_a_leak_in_every_field(
    repo, placeholder_denylist, capsys, field, spelling
):
    commit(repo, "fix: leaky", **AS_AUTHOR[field](spelling))

    code, out, err = run_main(repo, placeholder_denylist, capsys)

    assert code == 1
    assert f" {field}: denylist line 1" in err
    assert spelling not in err and spelling not in out


def test_a_denylist_term_written_in_a_compatibility_form_matches_a_plain_name():
    identities = [Identity("b" * 40, "Examplefinder", "e@example.com", "C", "c@example.com")]

    assert len(tool.find_leaks(identities, [FULLWIDTH])) == 1
    assert len(tool.find_leaks(identities, [LIGATURE])) == 1


def test_the_case_is_still_folded_after_normalising():
    identities = [Identity("c" * 40, "EXAMPLEFINDER", "e@example.com", "C", "c@example.com")]

    assert len(tool.find_leaks(identities, [PLACEHOLDER])) == 1
    assert len(tool.find_leaks(identities, [FULLWIDTH.upper()])) == 1


def test_a_tab_in_a_name_is_allowed_because_git_never_keeps_one_and_it_is_not_a_hidden_character():
    assert tool.has_hidden_character("a\tb") is False


def test_the_refusal_line_echoes_nothing_of_the_identity(repo, placeholder_denylist, capsys):
    commit(
        repo, "fix: odd", author=("Secret" + chr(0x200B) + "Person", "secret" + chr(0x200B) + "@example.com")
    )

    code, out, err = run_main(repo, placeholder_denylist, capsys)

    printed = out + err
    assert code == 1
    assert not [
        part for part in ("Secret", "Person", "secret", "example.com", chr(0x200B)) if part in printed
    ]
