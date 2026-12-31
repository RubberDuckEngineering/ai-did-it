"""Feature: a pull request adds a changelog fragment and never edits CHANGELOG.md; a release folds them in.

Every pull request used to add its entry at the top of the same CHANGELOG.md section, so each merge left
the next open pull request conflicting in that one file, and GitHub runs no CI on a conflicting pull request.
Now an entry is its own file, `changes/<branch-slug>.md`, and `tools/fold_changelog.py` writes the release
block and removes the fragments.

Acceptance criteria
- Given two fragments, when they are folded in either order of creation, then the result is the same bytes:
  sections in the CHANGELOG's order, then file name.
- Given a fold, then the release block is written under `## [Unreleased]` in the file's own format, the
  fragments are removed, a second run does nothing, and `--check` writes nothing and says whether there is
  something to fold.
- Given an unknown section, an empty fragment, a stray file, or text that could add a heading, a section, a
  second entry or an invisible character, then the fold is refused with exit 2 and writes nothing.
- Given two branches that each add a fragment, then they merge in either order without a conflict.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.tools.git_history import commit, git
from tools import fold_changelog
from tools.fold_changelog import SECTIONS, check_fragment, main, read_fragments, unreleased_part

REPO = Path(__file__).resolve().parents[2]
BASE = (
    "# Changelog\n\nIntro line.\n\n## [Unreleased]\n\n## [0.2.4] - 2026-11-12\n\n### Fixed\n\n"
    "- **Old.** An entry.\n\n## [0.1.0] - 2026-11-05\n\n### Added\n\n- First.\n"
)
ENTRY = "- **Title.** The text of an entry that\n  runs on a second line.\n"


def fragment(section: str = "Fixed", body: str = ENTRY) -> bytes:
    return f"section: {section}\n\n{body}".encode()


@pytest.fixture
def tree(tmp_path):
    """A folder with a CHANGELOG.md and an empty changes/ folder holding only its README."""
    (tmp_path / "changes").mkdir()
    (tmp_path / "changes" / "README.md").write_bytes(b"How to write a fragment.\n")
    (tmp_path / "CHANGELOG.md").write_bytes(BASE.encode("utf-8"))
    return tmp_path


def add(tree: Path, name: str, data: bytes) -> None:
    (tree / "changes" / name).write_bytes(data)


def fold(tree: Path, *extra: str, release: str = "0.3.0", date: str = "2026-12-31") -> int:
    return main(
        [
            "--changes",
            str(tree / "changes"),
            "--changelog",
            str(tree / "CHANGELOG.md"),
            "--release",
            release,
            "--date",
            date,
            *extra,
        ]
    )


def keeps_in_order(before: list[str], after: list[str]) -> bool:
    """Whether every line of `before` is in `after`, in the same order (new lines may sit between)."""
    remaining = iter(after)
    return all(line in remaining for line in before)


def changelog(tree: Path) -> str:
    return (tree / "CHANGELOG.md").read_bytes().decode("utf-8")


def fragment_names(tree: Path) -> list[str]:
    return sorted(path.name for path in (tree / "changes").iterdir())


# -- the fold --------------------------------------------------------------------------------------


def test_a_fold_writes_the_release_block_in_the_files_own_format_and_removes_the_fragment(tree, capsys):
    add(tree, "fix-a-thing.md", fragment("Fixed"))

    assert fold(tree) == 0

    assert changelog(tree) == BASE.replace(
        "## [Unreleased]\n\n",
        f"## [Unreleased]\n\n## [0.3.0] - 2026-12-31\n\n### Fixed\n\n{ENTRY}\n",
    )
    assert fragment_names(tree) == ["README.md"]
    assert "folded 1 fragment(s) into ## [0.3.0] - 2026-12-31: fix-a-thing.md" in capsys.readouterr().out


def test_sections_come_in_the_changelogs_order_and_entries_by_file_name(tree):
    add(tree, "zz-last.md", fragment("Security", "- **Z.** z\n"))
    add(tree, "bb-second.md", fragment("Fixed", "- **B.** b\n"))
    add(tree, "aa-first.md", fragment("Fixed", "- **A.** a\n"))
    add(tree, "cc-added.md", fragment("Added", "- **C.** c\n"))
    add(tree, "dd-changed.md", fragment("Changed", "- **D.** d\n"))
    add(tree, "ee-removed.md", fragment("Removed", "- **E.** e\n"))

    assert fold(tree) == 0

    block = changelog(tree).split("## [0.3.0] - 2026-12-31\n\n")[1].split("## [0.2.4]")[0]
    assert block == (
        "### Added\n\n- **C.** c\n\n### Changed\n\n- **D.** d\n\n### Removed\n\n- **E.** e\n\n"
        "### Fixed\n\n- **A.** a\n- **B.** b\n\n### Security\n\n- **Z.** z\n\n"
    )
    assert SECTIONS == ("Added", "Changed", "Removed", "Fixed", "Security")


def test_two_fragments_fold_to_the_same_bytes_whichever_was_created_or_listed_first(tmp_path, monkeypatch):
    real_iterdir = Path.iterdir
    results = []
    for created, listed_backwards in ((("one.md", "two.md"), False), (("two.md", "one.md"), True)):
        folder = tmp_path / created[0]
        (folder / "changes").mkdir(parents=True)
        (folder / "CHANGELOG.md").write_bytes(BASE.encode("utf-8"))
        for name in created:
            add(folder, name, fragment("Added", f"- **{name}.** text\n"))
        # the file system may list a folder in any order: list it forwards once and backwards once
        monkeypatch.setattr(
            Path,
            "iterdir",
            lambda path, backwards=listed_backwards: iter(
                sorted(real_iterdir(path), key=lambda item: item.name, reverse=backwards)
            ),
        )
        assert fold(folder) == 0
        results.append(changelog(folder))

    assert results[0] == results[1]
    assert results[0].index("one.md.") < results[0].index("two.md.")


def test_a_second_fold_finds_nothing_and_changes_nothing(tree, capsys):
    add(tree, "fix-a-thing.md", fragment())
    assert fold(tree) == 0
    after_first = changelog(tree)
    capsys.readouterr()

    assert fold(tree) == 0

    assert changelog(tree) == after_first
    assert capsys.readouterr().out == "nothing to fold\n"


def test_a_fold_with_no_changes_folder_has_nothing_to_fold(tmp_path, capsys):
    (tmp_path / "CHANGELOG.md").write_bytes(BASE.encode("utf-8"))

    assert fold(tmp_path) == 0

    assert capsys.readouterr().out == "nothing to fold\n"
    assert (tmp_path / "CHANGELOG.md").read_bytes() == BASE.encode("utf-8")


def test_a_fold_keeps_every_other_line_of_the_changelog_byte_for_byte(tree):
    add(tree, "a.md", fragment("Added"))
    before = BASE.split("\n")

    assert fold(tree) == 0

    after = changelog(tree).split("\n")
    assert keeps_in_order(before, after)
    assert [line for line in after if line.startswith("## [")] == [
        "## [Unreleased]",
        "## [0.3.0] - 2026-12-31",
        "## [0.2.4] - 2026-11-12",
        "## [0.1.0] - 2026-11-05",
    ]


# -- --check ---------------------------------------------------------------------------------------


def test_check_writes_nothing_and_exits_1_when_there_is_something_to_fold(tree, capsys):
    add(tree, "fix-a-thing.md", fragment())

    assert fold(tree, "--check") == 1

    assert changelog(tree) == BASE
    assert fragment_names(tree) == ["README.md", "fix-a-thing.md"]
    assert (
        capsys.readouterr().out == "would fold 1 fragment(s) into ## [0.3.0] - 2026-12-31: fix-a-thing.md\n"
    )


def test_check_exits_0_when_there_is_nothing_to_fold(tree, capsys):
    assert fold(tree, "--check") == 0

    assert capsys.readouterr().out == "nothing to fold\n"


def test_check_without_a_release_lists_the_fragments_and_needs_no_changelog(tmp_path, capsys):
    (tmp_path / "changes").mkdir()
    add(tmp_path, "b.md", fragment())
    add(tmp_path, "a.md", fragment("Added"))

    assert main(["--check", "--changes", str(tmp_path / "changes")]) == 1

    assert capsys.readouterr().out == "2 fragment(s) to fold: a.md, b.md\n"


def test_check_exits_2_when_a_fragment_is_invalid_and_still_writes_nothing(tree):
    add(tree, "bad.md", fragment("Nope"))

    assert fold(tree, "--check") == 2

    assert changelog(tree) == BASE and fragment_names(tree) == ["README.md", "bad.md"]


# -- what is refused -------------------------------------------------------------------------------


def refused(tree: Path, capsys, *extra: str, release: str = "0.3.0", date: str = "2026-12-31") -> str:
    assert fold(tree, *extra, release=release, date=date) == 2
    assert changelog(tree) == BASE
    captured = capsys.readouterr()
    assert captured.out == ""
    return captured.err


def test_an_unknown_section_is_refused_and_nothing_is_written(tree, capsys):
    add(tree, "bad.md", fragment("Improved"))

    err = refused(tree, capsys)

    assert "'bad.md': line 1: unknown section, one of Added, Changed, Removed, Fixed, Security" in err
    assert fragment_names(tree) == ["README.md", "bad.md"]


def test_one_invalid_fragment_stops_the_fold_of_the_valid_ones_too(tree, capsys):
    add(tree, "good.md", fragment())
    add(tree, "bad.md", fragment("Nope"))

    refused(tree, capsys)

    assert fragment_names(tree) == ["README.md", "bad.md", "good.md"]


EMPTY = [
    (b"", "the file must end with exactly one line feed"),
    (b"\n", "the entry is empty"),
    (b"section: Fixed\n", "the entry is empty"),
    (b"section: Fixed\n\n", "the file must end with exactly one line feed"),
    (b"section: Fixed\n\n- \n", "line 3: the entry must start with `- ` and some text"),
    (b"section: Fixed\n\n-\n", "line 3: the entry must start with `- ` and some text"),
    (b"section: Fixed\n\n   \n", "line 3: the entry must start with `- ` and some text"),
]


@pytest.mark.parametrize(
    ("data", "rule"),
    EMPTY,
    ids=[
        "zero-bytes",
        "one-line-feed",
        "header-only",
        "header-and-blank",
        "empty-bullet",
        "bare-dash",
        "spaces",
    ],
)
def test_an_empty_fragment_is_refused_for_that_reason(tree, capsys, data, rule):
    add(tree, "empty.md", data)

    err = refused(tree, capsys)

    assert f"'empty.md': {rule}" in err


def test_a_fragment_that_does_not_end_with_one_line_feed_is_refused(tree, capsys):
    add(tree, "a.md", b"section: Fixed\n\n- **A.** a")
    add(tree, "b.md", b"section: Fixed\n\n- **B.** b\n\n")

    err = refused(tree, capsys)

    assert err.count("the file must end with exactly one line feed") == 2


HOSTILE = [
    ("tag-character", "- **A.** a" + chr(0xE0041) + "\n"),
    ("bidi-override", "- **A.** a" + chr(0x202E) + "\n"),
    ("accented-letter", "- **A.** caf" + chr(0xE9) + "\n"),
    ("nul", "- **A.** a\x00b\n"),
    ("carriage-return", "- **A.** a\r\n"),
    ("lone-carriage-return", "- **A.** a\rb\n"),
    ("tab", "- **A.**\ta\n"),
    ("delete", "- **A.** a\x7fb\n"),
    ("release-heading", "- **A.** a\n## [9.9.9] - 2030-01-01\n"),
    ("section-heading", "- **A.** a\n### Added\n"),
    ("indented-release-heading", "- **A.** a\n  ## [9.9.9] - 2030-01-01\n"),
    ("indented-section-heading", "- **A.** a\n  ### Added\n"),
    ("heading-as-the-entry", "## [9.9.9] - 2030-01-01\n"),
    ("second-entry", "- **A.** a\n- **B.** b\n"),
    ("unindented-continuation", "- **A.** a\nrunning on\n"),
    ("one-space-continuation", "- **A.** a\n runs on\n"),
    ("blank-line-inside", "- **A.** a\n\n  more\n"),
    ("trailing-space", "- **A.** a \n"),
    ("trailing-space-on-continuation", "- **A.** a\n  b \n"),
    ("not-a-bullet", "A paragraph.\n"),
    ("star-bullet", "* **A.** a\n"),
]


@pytest.mark.parametrize("body", [pytest.param(body, id=name) for name, body in HOSTILE])
def test_text_that_could_add_a_heading_a_section_an_entry_or_an_invisible_character_is_refused(
    tree, capsys, body
):
    add(tree, "hostile.md", fragment("Fixed", body))

    err = refused(tree, capsys)

    assert "'hostile.md': " in err
    assert all(32 <= ord(character) <= 126 or character == "\n" for character in err), "never echoed raw"
    assert "9.9.9" not in changelog(tree)


@pytest.mark.parametrize(
    "first",
    [
        "Section: Fixed",
        "section:Fixed",
        "section: fixed",
        "section: Fixed ",
        " section: Fixed",
        "section: Fixed: x",
    ],
)
def test_the_section_line_is_exact(tree, capsys, first):
    add(tree, "odd.md", f"{first}\n\n{ENTRY}".encode())

    refused(tree, capsys)


def test_the_second_line_must_be_blank(tree, capsys):
    add(tree, "odd.md", f"section: Fixed\n{ENTRY}".encode("ascii"))

    assert "line 2: must be blank" in refused(tree, capsys)


@pytest.mark.parametrize(
    "name",
    [
        "notes.txt",
        "Notes.md",
        "-leading-hyphen.md",
        "has space.md",
        "under_score.md",
        "a.md.txt",
        "a" * 81 + ".md",
        "tags" + chr(0xE0041) + ".md",
        "bidi" + chr(0x202E) + ".md",
        "caf" + chr(0xE9) + ".md",
        ".hidden.md",
    ],
    ids=[
        "txt",
        "capital",
        "leading-hyphen",
        "space",
        "underscore",
        "double-extension",
        "too-long",
        "tag-character",
        "bidi-override",
        "accent",
        "dot-file",
    ],
)
def test_a_file_in_changes_that_is_not_a_fragment_is_refused_and_its_name_is_never_echoed_raw(
    tree, capsys, name
):
    try:
        add(tree, name, fragment())
    except OSError:
        pytest.skip("this file system cannot hold that name")

    err = refused(tree, capsys)

    assert "not a fragment name" in err
    assert all(32 <= ord(character) <= 126 or character == "\n" for character in err)


def test_a_folder_in_changes_is_refused(tree, capsys):
    (tree / "changes" / "x.md").mkdir()

    assert "'x.md': could not be read (" in refused(tree, capsys)


def test_the_readme_in_changes_is_not_a_fragment_and_stays(tree):
    add(tree, "a.md", fragment())

    assert fold(tree) == 0

    assert (tree / "changes" / "README.md").read_bytes() == b"How to write a fragment.\n"


@pytest.mark.parametrize("release", ["1.2", "v1.2.3", "1.2.3.4", "1.2.x", "", "1.2.3-rc1"])
def test_a_release_that_is_not_a_version_is_refused(tree, capsys, release):
    add(tree, "a.md", fragment())

    assert "--release must be a version" in refused(tree, capsys, release=release)


@pytest.mark.parametrize("date", ["2026-13-01", "2026-02-30", "2026-1-1", "26-01-01", "2026/01/01", ""])
def test_a_date_that_is_not_a_real_iso_date_is_refused(tree, capsys, date):
    add(tree, "a.md", fragment())

    assert "--date must be a real date" in refused(tree, capsys, date=date)


def test_a_release_that_already_has_a_heading_is_refused(tree, capsys):
    add(tree, "a.md", fragment())

    assert "already has a heading for that release" in refused(tree, capsys, release="0.2.4")


def test_a_fold_needs_a_release_and_a_date_unless_it_only_checks(tree, capsys):
    add(tree, "a.md", fragment())

    with pytest.raises(SystemExit) as stop:
        main(["--changes", str(tree / "changes"), "--changelog", str(tree / "CHANGELOG.md")])

    assert stop.value.code == 2
    assert "--release and --date are required" in capsys.readouterr().err
    assert changelog(tree) == BASE


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (BASE.replace("## [Unreleased]\n", ""), "exactly one `## [Unreleased]` line"),
        (BASE.replace("## [Unreleased]\n", "## [Unreleased]\n\n## [Unreleased]\n"), "exactly one"),
        (
            BASE.replace("## [Unreleased]\n\n", "## [Unreleased]\n\n- **Left.** here\n\n"),
            "an entry is still under",
        ),
        (BASE.replace("## [Unreleased]\n\n", "## [Unreleased]\n\n### Added\n\n"), "an entry is still under"),
        (BASE.replace("\n", "\r\n"), "carriage return"),
    ],
    ids=["no-heading", "two-headings", "entry-left", "heading-left", "crlf"],
)
def test_a_changelog_that_cannot_take_the_block_is_refused(tree, capsys, text, message):
    add(tree, "a.md", fragment())
    (tree / "CHANGELOG.md").write_bytes(text.encode("utf-8"))

    assert fold(tree) == 2

    assert message in capsys.readouterr().err
    assert (tree / "CHANGELOG.md").read_bytes() == text.encode("utf-8")
    assert fragment_names(tree) == ["README.md", "a.md"]


def test_a_changelog_that_is_missing_or_not_utf8_is_refused(tree, capsys):
    add(tree, "a.md", fragment())
    (tree / "CHANGELOG.md").write_bytes(b"\xff\xfe\n")

    assert fold(tree) == 2
    assert "CHANGELOG.md could not be read (UnicodeDecodeError)" in capsys.readouterr().err

    (tree / "CHANGELOG.md").unlink()
    assert fold(tree) == 2
    assert "CHANGELOG.md could not be read (FileNotFoundError)" in capsys.readouterr().err


def test_an_unreadable_fragment_is_reported_by_its_class_only(tree, capsys, monkeypatch):
    add(tree, "a.md", fragment())
    real = Path.read_bytes

    def read(path):
        if path.name == "a.md":
            raise PermissionError("secret-path-and-contents")
        return real(path)

    monkeypatch.setattr(Path, "read_bytes", read)

    assert fold(tree) == 2

    err = capsys.readouterr().err
    assert "'a.md': could not be read (PermissionError)" in err and "secret" not in err


def test_a_changelog_that_cannot_be_written_is_refused_and_no_fragment_is_removed(tree, capsys, monkeypatch):
    add(tree, "a.md", fragment())
    real = Path.write_bytes

    def write(path, data):
        if path.name == "CHANGELOG.md":
            raise OSError("secret-path-and-contents")
        return real(path, data)

    monkeypatch.setattr(Path, "write_bytes", write)

    assert fold(tree) == 2

    err = capsys.readouterr().err
    assert "CHANGELOG.md could not be written (OSError)" in err and "secret" not in err
    assert fragment_names(tree) == ["README.md", "a.md"]


def test_a_fragment_that_cannot_be_removed_is_reported_and_the_others_still_go(tree, capsys, monkeypatch):
    add(tree, "a.md", fragment())
    add(tree, "b.md", fragment("Added"))
    real = Path.unlink

    def unlink(path, *args, **kwargs):
        if path.name == "a.md":
            raise PermissionError("secret-path-and-contents")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)

    assert fold(tree) == 2

    err = capsys.readouterr().err
    assert "'a.md': could not be removed (PermissionError)" in err and "secret" not in err
    assert fragment_names(tree) == ["README.md", "a.md"]


# -- the pieces ------------------------------------------------------------------------------------


def test_a_valid_fragment_is_read_with_its_body_as_written():
    found, errors = check_fragment("x.md", fragment("Security", ENTRY))

    assert errors == [] and found == fold_changelog.Fragment("x.md", "Security", ENTRY)


def test_every_rule_a_fragment_breaks_is_listed_not_just_the_first():
    _, errors = check_fragment("x.md", b"section: Nope\n\n- ok \nrunning\n  ## heading\n")

    assert len(errors) == 4, errors


def test_the_unreleased_part_is_the_lines_up_to_the_next_release_heading():
    assert unreleased_part(BASE) == [""]
    assert unreleased_part("## [Unreleased]\n- a\n## [1.0.0] - 2026-01-01\n- b\n") == ["- a"]
    assert unreleased_part("## [Unreleased]\n- a\n") == ["- a", ""]
    assert unreleased_part("# Changelog\n") is None


def test_read_fragments_sorts_by_section_then_name(tree):
    add(tree, "b.md", fragment("Security"))
    add(tree, "a.md", fragment("Security"))
    add(tree, "c.md", fragment("Added"))

    found, errors = read_fragments(tree / "changes")

    assert errors == [] and [(f.section, f.name) for f in found] == [
        ("Added", "c.md"),
        ("Security", "a.md"),
        ("Security", "b.md"),
    ]


# -- the real files --------------------------------------------------------------------------------


def test_the_real_changelog_folded_in_a_copy_keeps_every_heading_and_gains_one(tmp_path):
    copy = tmp_path / "copy"
    (copy / "changes").mkdir(parents=True)
    real = (REPO / "CHANGELOG.md").read_bytes()
    (copy / "CHANGELOG.md").write_bytes(real)
    count = 0
    real_changes = REPO / "changes"
    for path in sorted(real_changes.iterdir()) if real_changes.is_dir() else []:
        (copy / "changes" / path.name).write_bytes(path.read_bytes())
        count += path.name != "README.md"

    assert fold(copy, release="9.9.9", date="2030-01-01") == 0

    before = real.decode("utf-8").split("\n")
    after = changelog(copy).split("\n")
    headings = [line for line in before if line.startswith("## [")]
    assert keeps_in_order(before, after), "every old line is kept, in order"
    if count:
        assert "## [9.9.9] - 2030-01-01" in after
        assert after.index("## [9.9.9] - 2030-01-01") == after.index("## [Unreleased]") + 2
        assert (
            sum(line.startswith("- ") for line in after)
            == sum(line.startswith("- ") for line in before) + count
        )
    assert [
        line for line in after if line.startswith("## [") and line != "## [9.9.9] - 2030-01-01"
    ] == headings
    assert not any(line.startswith("## [9.9.9]") for line in before)


# -- two branches that each add a fragment ---------------------------------------------------------


def merge_tree(repo: Path, one: str, other: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "merge-tree", "--write-tree", "--name-only", one, other],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_two_branches_that_each_add_a_fragment_merge_in_either_order_without_a_conflict(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "changes").mkdir()
    (tmp_path / "changes" / "README.md").write_bytes(b"How to write a fragment.\n")
    (tmp_path / "CHANGELOG.md").write_bytes(BASE.encode("utf-8"))
    git(tmp_path, "add", "-A")
    commit(tmp_path, "base")
    for branch, section in (("one", "Added"), ("two", "Fixed")):
        git(tmp_path, "switch", "-q", "-c", branch, "main")
        add(tmp_path, f"{branch}-a-change.md", fragment(section, f"- **{branch}.** text\n"))
        git(tmp_path, "add", "-A")
        commit(tmp_path, branch)

    forward, backward = merge_tree(tmp_path, "one", "two"), merge_tree(tmp_path, "two", "one")

    assert (forward.returncode, backward.returncode) == (0, 0)
    assert forward.stdout.split("\n")[0] == backward.stdout.split("\n")[0], "the same merged tree"


def test_two_branches_that_each_edit_the_top_of_the_changelog_do_conflict(tmp_path):
    """The problem the fragments remove, so the row above is not vacuous."""
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "CHANGELOG.md").write_bytes(BASE.encode("utf-8"))
    git(tmp_path, "add", "-A")
    commit(tmp_path, "base")
    for branch in ("one", "two"):
        git(tmp_path, "switch", "-q", "-c", branch, "main")
        text = BASE.replace(
            "## [Unreleased]\n\n", f"## [Unreleased]\n\n### Added\n\n- **{branch}.** text\n\n"
        )
        (tmp_path / "CHANGELOG.md").write_bytes(text.encode("utf-8"))
        git(tmp_path, "add", "-A")
        commit(tmp_path, branch)

    assert merge_tree(tmp_path, "one", "two").returncode == 1
