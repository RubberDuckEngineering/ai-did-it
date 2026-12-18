"""Feature: a lane's allowed areas decide what counts as a crash leftover.

The lane contract already says which paths a lane may edit (`allowed paths` in the handoff note, and the
kickoff's `Allowed paths:` line). `scripts/set-aside.py` reads those lines and matches each changed path
against them. It does not invent a list, and it matches by hand-written rules, not `fnmatch`, so the same
path gives the same answer on every OS and Python version.

Acceptance criteria
- Given the handoff note names allowed paths, when they are read, then every glob in the line is found,
  however it is separated or quoted.
- Given no handoff line and a kickoff line, when they are read, then the kickoff's globs are used.
- Given neither names a path, when they are read, then there are no areas, so everything is outside.
- Given a glob and a repo-relative path, when they are matched, then `**`, `*`, `?` and a trailing `/`
  mean what the contract says, and case counts.
- Given a path that is absolute, climbs out with `..`, or carries a backslash, when it is matched, then it
  never matches anything.
"""

from __future__ import annotations

import importlib.util

import pytest

from aididit._pack import PACK_DIR


@pytest.fixture(scope="module")
def aside():
    spec = importlib.util.spec_from_file_location(
        "aididit.pack.scripts.set_aside", PACK_DIR / "scripts/set-aside.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HANDOFF = """# Handoff: lane l3, iterate -> deliver
as at: 2026-12-18T20:00Z / abc1234

## Lane
- item: AID-3 - Lanes set aside crash leftovers
- next command: x lane:l3 item:AID-3
- worktree: /work/l3   branch: feat/set-aside
- spec dir: specs/003-x/   reserved ADR: none
- allowed paths: {line}
- run: lane 1 of 1; runner: inline; merge: human
"""


@pytest.mark.parametrize(
    "line, expected",
    [
        ("src/**, tests/**, CHANGELOG.md", ["src/**", "tests/**", "CHANGELOG.md"]),
        ("src/** tests/**   docs/", ["src/**", "tests/**", "docs/"]),
        ("`src/**`, `tests/**`", ["src/**", "tests/**"]),
        ("\"src/**\", 'tests/**'", ["src/**", "tests/**"]),
        ("src/**,\ttests/**", ["src/**", "tests/**"]),
        ("src/**, src/**", ["src/**"]),
    ],
)
def test_the_handoff_line_is_split_on_commas_and_whitespace(aside, line, expected):
    assert aside.areas_from_handoff(HANDOFF.format(line=line)) == expected


@pytest.mark.parametrize("line", ["", "   ", "<globs>", "none"])
def test_a_handoff_line_with_no_glob_gives_no_areas(aside, line):
    assert aside.areas_from_handoff(HANDOFF.format(line=line)) == []


def test_a_handoff_with_no_allowed_paths_line_gives_none(aside):
    assert aside.areas_from_handoff("# Handoff\n- item: x\n") is None


def test_the_kickoff_line_is_read_from_a_prompt_file(aside):
    prompt = "Worktree (all code work here): /w\nAllowed paths: src/**, docs/\nMerge: human\n"

    assert aside.areas_from_kickoff(prompt) == ["src/**", "docs/"]
    assert aside.areas_from_kickoff("nothing here\n") is None
    assert aside.areas_from_kickoff("Allowed paths: {ALLOWED_PATHS}\n") == []


@pytest.mark.parametrize(
    "glob, path, expected",
    [
        ("src/a.py", "src/a.py", True),
        ("src/a.py", "src/b.py", False),
        ("src", "src/a.py", False),
        ("src/", "src/a.py", True),
        ("src/", "src/deep/er/a.py", True),
        ("src/", "src", False),
        ("src/**", "src/a.py", True),
        ("src/**", "src/deep/er/a.py", True),
        ("src/**", "src", False),
        ("**", "anything/at/all.txt", True),
        ("**", "top.txt", True),
        ("src/*.py", "src/a.py", True),
        ("src/*.py", "src/deep/a.py", False),
        ("src/*", "src/a.py", True),
        ("src/*", "src/deep/a.py", False),
        ("*.md", "README.md", True),
        ("*.md", "docs/README.md", False),
        ("**/*.md", "README.md", True),
        ("**/*.md", "docs/deep/README.md", True),
        ("**/*.md", "docs/README.txt", False),
        ("src/**/a.py", "src/a.py", True),
        ("src/**/a.py", "src/x/y/a.py", True),
        ("src/**/a.py", "src/x/y/b.py", False),
        ("src/?.py", "src/a.py", True),
        ("src/?.py", "src/ab.py", False),
        ("src/?.py", "src//.py", False),
        ("a**b/c", "axxb/c", True),
        ("a**b/c", "axx/yb/c", False),
        ("src/[ab].py", "src/[ab].py", True),
        ("src/[ab].py", "src/a.py", False),
        ("src/a.py", "SRC/a.py", False),
        ("Src/**", "src/a.py", False),
        ("src/a(1).py", "src/a(1).py", True),
        ("src/a+b.py", "src/aab.py", False),
    ],
)
def test_the_glob_rules_of_the_contract(aside, glob, path, expected):
    assert aside.matches(path, glob) is expected


@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "../outside.txt",
        "src/../../outside.txt",
        "src/..",
        "C:/x/y.py",
        "src\\a.py",
        "",
        "./a.py",
    ],
)
def test_an_unsafe_path_never_matches_even_the_widest_glob(aside, path):
    assert aside.normalise(path) is None
    assert aside.matches(path, "**") is False
    assert aside.inside(path, ["**", "src/", "*"]) is False


@pytest.mark.parametrize("glob", ["", "/src/**", "../**", "src/../x", "a\\b", "C:/x"])
def test_an_unsafe_glob_matches_nothing(aside, glob):
    assert aside.matches("src/a.py", glob) is False


def test_a_path_is_inside_when_any_area_matches_and_nothing_is_inside_with_no_areas(aside):
    assert aside.inside("src/a.py", ["docs/", "src/**"]) is True
    assert aside.inside("src/a.py", ["docs/", "tests/**"]) is False
    assert aside.inside("src/a.py", []) is False
