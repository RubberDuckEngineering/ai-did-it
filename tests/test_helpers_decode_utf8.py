"""Feature: the test helpers decode what git and the scripts print as UTF-8, whatever the platform's locale.

A subprocess call in text mode with no `encoding=` decodes with the locale's code page: cp1252 on Windows.
Git prints a branch name or a path as UTF-8, so a name with a tag character (UTF-8 byte 0x81) or a character
above U+00FF broke that decode in the reader thread (`UnicodeDecodeError: 'charmap' codec can't decode byte
0x81`, logged as an unhandled thread exception) while every test still passed. The same holds for a text read
of a file with no `encoding=`.

Acceptance criteria
- Given the tests tree, when its source is searched, then no `subprocess` call in text mode (`text=True` or
  `universal_newlines=True`) lacks an `encoding=` keyword, and no text read (`read_text`, `open` for reading)
  lacks an encoding.
- Given each helper that runs git, when it runs, then it asks for UTF-8.
- Given a branch name with tag characters and a character above U+00FF, when a helper runs git, then the
  name comes back intact.

The reading of a cp1252 locale cannot be forced from inside one process on Python 3.11 and later (`locale` is
read in C), so the rows check what each helper asks for, and the search covers every call, the way the guard
for `splitlines` does.
"""

from __future__ import annotations

import ast
import importlib
import subprocess
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
SUBPROCESS_CALLS = frozenset({"run", "Popen", "check_output", "check_call", "call"})
# Modules whose `open` is not the text-file `open` (binary or other): never searched.
OTHER_OPEN = frozenset({"os", "io", "zipfile", "tarfile", "gzip", "bz2", "lzma", "webbrowser", "codecs"})
# A site that may stay, with the reason. Empty: every site decodes as UTF-8. A site added here fails
# `test_nothing_is_left_on_purpose`, which is how the list is kept honest.
LEFT_ON_PURPOSE: dict[str, str] = {}


def _name_and_owner(call: ast.Call) -> tuple[str, str]:
    if isinstance(call.func, ast.Attribute):
        return call.func.attr, ast.unparse(call.func.value)
    return getattr(call.func, "id", ""), ""


def _true(call: ast.Call, *names: str) -> bool:
    return any(
        keyword.arg in names and isinstance(keyword.value, ast.Constant) and keyword.value.value is True
        for keyword in call.keywords
    )


def _has(call: ast.Call, keyword_name: str, position: int | None = None) -> bool:
    return any(keyword.arg == keyword_name for keyword in call.keywords) or (
        position is not None and len(call.args) > position
    )


def _mode(call: ast.Call, position: int) -> str:
    for keyword in call.keywords:
        if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
            return str(keyword.value.value)
    if len(call.args) > position and isinstance(call.args[position], ast.Constant):
        return str(call.args[position].value)
    return "r"


def findings(source: str) -> list[tuple[int, str]]:
    """The (line, what) of every text decode with no encoding in the source."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name, owner = _name_and_owner(node)
        if name in SUBPROCESS_CALLS and owner in ("subprocess", ""):
            if _true(node, "text", "universal_newlines") and not _has(node, "encoding"):
                found.append((node.lineno, f"subprocess.{name} in text mode, no encoding"))
        elif name == "read_text" and not _has(node, "encoding", 0):
            found.append((node.lineno, "read_text without an encoding"))
        elif name == "open" and owner not in OTHER_OPEN:
            builtin = owner == ""
            mode = _mode(node, 1 if builtin else 0)
            reads_text = "b" not in mode and not any(letter in mode for letter in "wax+")
            if reads_text and not _has(node, "encoding", 3 if builtin else 2):
                found.append((node.lineno, "open for reading without an encoding"))
    return sorted(found)


def tree_findings() -> list[str]:
    out = []
    for path in sorted(TESTS.rglob("*.py")):
        relative = path.relative_to(TESTS.parent).as_posix()
        for line, what in findings(path.read_text(encoding="utf-8")):
            if f"{relative}:{line}" not in LEFT_ON_PURPOSE:
                out.append(f"{relative}:{line} {what}")
    return out


def test_no_test_helper_decodes_with_the_locale_code_page():
    assert tree_findings() == []


def test_nothing_is_left_on_purpose():
    assert LEFT_ON_PURPOSE == {}


@pytest.mark.parametrize(
    "source",
    [
        "subprocess.run(['git'], capture_output=True, text=True)",
        "subprocess.run(['git'], universal_newlines=True)",
        "subprocess.Popen(['git'], stdout=subprocess.PIPE, text=True)",
        "subprocess.check_output(['git'], text=True)",
        "run(['git'], text=True)",
        "path.read_text()",
        "open('f')",
        "open('f', 'r')",
        "path.open()",
        "path.open('r')",
    ],
)
def test_the_search_finds_what_it_is_meant_to_find(source):
    assert len(findings(source)) == 1


@pytest.mark.parametrize(
    "source",
    [
        "subprocess.run(['git'], capture_output=True, text=True, encoding='utf-8')",
        "subprocess.run(['git'], capture_output=True)",
        "subprocess.run(['git'], text=False)",
        "path.read_text('utf-8')",
        "path.read_text(encoding='utf-8')",
        "open('f', encoding='utf-8')",
        "open('f', 'r', -1, 'utf-8')",
        "open('f', 'rb')",
        "open('f', 'w')",
        "path.open('wb')",
        "path.open('rb')",
        "path.open('r', -1, 'utf-8')",
        "os.open('f', 0)",
        "zipfile.open('f')",
    ],
)
def test_the_search_leaves_alone_what_already_decodes_or_is_not_text(source):
    assert findings(source) == []


# -- each helper that runs git asks for UTF-8 ------------------------------------------------------------

GIT_HELPERS = [
    "tests.pack.test_push_branch",
    "tests.pack.test_rebuild_lanes",
    "tests.pack.test_resume_drill",
    "tests.pack.test_set_aside",
    "tests.pack.test_set_aside_drill",
    "tests.pack.test_set_aside_names",
    "tests.tools.git_history",
]


@pytest.mark.parametrize("module", GIT_HELPERS)
def test_a_git_helper_asks_for_utf8(module, tmp_path, monkeypatch):
    asked = []

    def fake_run(command, *args, **kwargs):
        asked.append(kwargs)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    importlib.import_module(module).git(tmp_path, "status")

    assert [kwargs.get("encoding") for kwargs in asked] == ["utf-8"]


# -- a name with tag characters and a character above U+00FF comes back intact ----------------------------

TAGGED = "AID-4-" + "".join(chr(0xE0000 + ord(letter)) for letter in "tag") + chr(0x20AC) + "-x"


def test_a_branch_name_with_tag_characters_comes_back_intact(tmp_path):
    from tests.pack.test_rebuild_lanes import git

    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "x")
    try:
        git(tmp_path, "branch", TAGGED)
    except AssertionError:
        pytest.skip("this platform's git cannot make a branch with that name")

    assert TAGGED in git(tmp_path, "for-each-ref", "--format=%(refname:short)", "refs/heads").split("\n")
