"""Feature: no script ends a line at a character it was not told to.

`str.splitlines` ends a line at a line feed, a carriage return, U+2028, U+2029, U+0085, a vertical tab, a form
feed and the three separator controls U+001C to U+001E, and a viewer may draw some of them as a line end and
others as nothing. A config, a ledger or a task list read with it was read as more lines than a person saw,
and a setting or an entry hidden behind one was live for Python. The pack's scripts split text on the line
feed only (`split_lines` in `push-branch.py`), or reject the text first.

Acceptance criteria
- Given the pack's scripts and the repository's tools, when their source is searched, then no `splitlines(`,
  `.readlines(` or `.split()` with no argument is found outside the short list of reviewed exceptions below.
- Given an exception on the list that no longer exists in the source, when the test runs, then it fails, so
  the list cannot grow stale.
"""

from __future__ import annotations

import re
from pathlib import Path

from aididit._pack import PACK_DIR

ROOT = Path(__file__).resolve().parents[2]
PATTERN = re.compile(r"splitlines\(|\.readlines\(|\.split\(\)")
HARDENING = "git log or operator text read with splitlines: left for a follow-up hardening ticket"
DOCSTRING = "the first line of the module's own docstring, a fixed string"
# (file, a fragment of the line, why it is allowed). Everything else must split on the line feed only.
ALLOWED = (
    (
        "src/aididit/pack/scripts/resume-scan.py",
        "match.group(2).split()",
        "the fields of a line the entry pattern already matched: single spaces, no line break in them",
    ),
    ("tools/check_commit_identity.py", "log.splitlines()", HARDENING),
    ("tools/check_commit_identity.py", "args.denylist.read_text", "the operator's own denylist file"),
    ("tools/check_commit_identity.py", "__doc__.splitlines()[0]", DOCSTRING),
    ("tools/check_commit_timezone.py", "log.splitlines()", HARDENING),
    ("tools/check_commit_timezone.py", "__doc__.splitlines()[0]", DOCSTRING),
    (
        "tools/check_commit_timezone.py",
        "raw_date.split()[-1]",
        "git's raw date, `<seconds> <offset>`: fixed format",
    ),
    ("tools/commit_range.py", "__doc__.splitlines()[0]", DOCSTRING),
    ("tools/build_pack_zip.py", "__doc__.splitlines()[0]", DOCSTRING),
)


def _sources() -> list[Path]:
    return sorted([*(PACK_DIR / "scripts").glob("*.py"), *(ROOT / "tools").glob("*.py")])


def _hits() -> list[tuple[str, str]]:
    found = []
    for path in _sources():
        relative = path.relative_to(ROOT).as_posix()
        for line in path.read_text(encoding="utf-8").split("\n"):
            code = line.strip()
            if PATTERN.search(code) and not code.startswith("#"):
                found.append((relative, code))
    return found


def _allowed(relative: str, code: str) -> bool:
    return any(file == relative and fragment in code for file, fragment, _ in ALLOWED)


def test_the_search_finds_the_calls_it_is_meant_to_find():
    assert PATTERN.search("for line in text.splitlines():")
    assert PATTERN.search("lines = handle.readlines()")
    assert PATTERN.search("words = text.split()")
    assert not PATTERN.search('lines = text.split("\\n")')


def test_no_script_splits_lines_with_splitlines_outside_the_reviewed_exceptions():
    hits = [(file, code) for file, code in _hits() if not _allowed(file, code)]

    assert hits == []


def test_every_reviewed_exception_is_still_in_the_source():
    hits = _hits()

    stale = [
        (file, fragment)
        for file, fragment, _ in ALLOWED
        if not any(f == file and fragment in c for f, c in hits)
    ]
    assert stale == []
    assert all(reason for _, _, reason in ALLOWED)
