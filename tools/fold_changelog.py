"""Fold the changelog fragments in `changes/` into CHANGELOG.md under a release heading.

Usage:
    python -m tools.fold_changelog --release X.Y.Z --date YYYY-MM-DD [--check] [--changes DIR]
        [--changelog FILE]
    python -m tools.fold_changelog --check

A pull request with a user-visible change adds one file, `changes/<branch-slug>.md`, and never edits
CHANGELOG.md, so two pull requests can never touch the same line. A fragment is:

    section: Fixed

    - **Title.** The entry, exactly as it is written in CHANGELOG.md, with its continuation lines
      indented two spaces.

The section is one of Added, Changed, Removed, Fixed, Security. The body is one entry: it starts with `- `,
every other line starts with two spaces, nothing is blank, nothing looks like a heading, there is no trailing
space, and the text is printable ASCII (no tab, no carriage return, no invisible or bidirectional
character). Anything else is refused and nothing is written: a fragment cannot add a release heading, a
section or a second entry. `changes/README.md` is the one file in the folder that is not a fragment.

A fold writes the release block `## [X.Y.Z] - YYYY-MM-DD` right under `## [Unreleased]` (sections in the order
Added, Changed, Removed, Fixed, Security, entries by file name, so the result does not depend on the order
the fragments were merged in), then removes the fragments it folded. Run again, it finds none and does
nothing. `--check` writes nothing and says what a fold would do.

Exit codes:
    0  folded, or nothing to fold
    1  with --check only: there are fragments to fold (and all of them are valid)
    2  refused, nothing written: an invalid fragment or file in changes/, a bad version or date, a release
       heading already in CHANGELOG.md, no `## [Unreleased]` line, an entry still under it, or a file
       that cannot be read or written
"""

from __future__ import annotations

import argparse
import datetime
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

SECTIONS = ("Added", "Changed", "Removed", "Fixed", "Security")
FRAGMENT_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,79}\.md")
SECTION_LINE = re.compile(r"section: ([A-Za-z]+)")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
README = "README.md"
UNRELEASED = "## [Unreleased]"
RELEASE_PREFIX = "## ["
DEFAULT_CHANGES = Path("changes")
DEFAULT_CHANGELOG = Path("CHANGELOG.md")
NOTHING = "nothing to fold"


class Fragment(NamedTuple):
    name: str
    section: str
    body: str  # the entry, ending with a line feed


def check_fragment(name: str, data: bytes) -> tuple[Fragment | None, list[str]]:
    """The fragment in `data`, or None and every rule it breaks (a line number or a rule, never its text)."""
    for index, byte in enumerate(data):
        if byte != 10 and not 32 <= byte <= 126:
            number = data[:index].count(b"\n") + 1
            return None, [f"line {number}: a character that is not printable ASCII"]
    text = data.decode("ascii")
    if not text.endswith("\n") or text.endswith("\n\n"):
        return None, ["the file must end with exactly one line feed"]
    lines = text.split("\n")[:-1]
    errors = []
    found = SECTION_LINE.fullmatch(lines[0])
    if found is None:
        errors.append("line 1: must be `section: <Name>`")
    elif found.group(1) not in SECTIONS:
        errors.append(f"line 1: unknown section, one of {', '.join(SECTIONS)}")
    if len(lines) < 2 or lines[1] != "":
        errors.append("line 2: must be blank")
    body = lines[2:]
    if not body:
        errors.append("the entry is empty")
    for number, line in enumerate(body, 3):
        if number == 3 and (not line.startswith("- ") or not line[2:].strip()):
            errors.append("line 3: the entry must start with `- ` and some text")
        elif number > 3 and not line.startswith("  "):
            errors.append(
                f"line {number}: continuation lines are indented two spaces (one entry per fragment)"
            )
        if line != line.rstrip():
            errors.append(f"line {number}: trailing space")
        if line.lstrip().startswith("#"):
            errors.append(f"line {number}: a fragment holds no heading")
        if number > 3 and not line.strip():
            errors.append(f"line {number}: blank line inside the entry")
    if errors:
        return None, errors
    return Fragment(name, found.group(1), "".join(line + "\n" for line in body)), []


def read_fragments(directory: Path) -> tuple[list[Fragment], list[str]]:
    """Every fragment in `directory`, in fold order (section, then file name), and every error found."""
    if not directory.is_dir():
        return [], []
    fragments, errors = [], []
    for path in sorted(directory.iterdir(), key=lambda item: item.name):
        name = path.name
        if name == README:
            continue
        if not FRAGMENT_NAME.fullmatch(name):
            errors.append(f"{name!a}: not a fragment name (a-z, 0-9 and hyphens, ending .md)")
            continue
        try:
            data = path.read_bytes()
        except OSError as error:
            errors.append(f"{name!a}: could not be read ({type(error).__name__})")
            continue
        fragment, problems = check_fragment(name, data)
        errors.extend(f"{name!a}: {problem}" for problem in problems)
        if fragment is not None:
            fragments.append(fragment)
    return sorted(fragments, key=lambda item: (SECTIONS.index(item.section), item.name)), errors


def unreleased_part(text: str) -> list[str] | None:
    """The lines under `## [Unreleased]` up to the next release heading; None without exactly one."""
    lines = text.split("\n")
    if lines.count(UNRELEASED) != 1:
        return None
    start = lines.index(UNRELEASED)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith(RELEASE_PREFIX)), len(lines))
    return lines[start + 1 : end]


def render_release(version: str, date: str, fragments: Sequence[Fragment]) -> str:
    out = [f"## [{version}] - {date}\n\n"]
    for section in SECTIONS:
        entries = [fragment.body for fragment in fragments if fragment.section == section]
        if entries:
            out.append(f"### {section}\n\n{''.join(entries)}\n")
    return "".join(out)


def fold_text(text: str, version: str, date: str, fragments: Sequence[Fragment]) -> str:
    """CHANGELOG.md's text with the release block under `## [Unreleased]`; the caller has checked the text."""
    lines = text.split("\n")
    start = lines.index(UNRELEASED)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith(RELEASE_PREFIX)), len(lines))
    head = "\n".join(lines[: start + 1]) + "\n\n"
    return head + render_release(version, date, fragments) + "\n".join(lines[end:])


def problems_with_release(text: str, version: str | None, date: str | None) -> list[str]:
    errors = []
    if version is None or VERSION.fullmatch(version) is None:
        errors.append("--release must be a version such as 0.3.0")
    if date is None or DATE.fullmatch(date) is None or not _real_date(date):
        errors.append("--date must be a real date written YYYY-MM-DD")
    part = unreleased_part(text)
    if "\r" in text:
        errors.append("CHANGELOG.md holds a carriage return")
    elif part is None:
        errors.append(f"CHANGELOG.md must hold exactly one `{UNRELEASED}` line")
    elif any(line.strip() for line in part):
        errors.append(f"an entry is still under `{UNRELEASED}`: move it into a fragment")
    elif any(line.startswith(f"{RELEASE_PREFIX}{version}]") for line in text.split("\n")):
        errors.append("CHANGELOG.md already has a heading for that release")
    return errors


def _real_date(value: str) -> bool:
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--release", help="the version of the release heading, such as 0.3.0")
    parser.add_argument("--date", help="the date of the release heading, YYYY-MM-DD")
    parser.add_argument(
        "--check", action="store_true", help="write nothing; exit 1 when there is something to fold"
    )
    parser.add_argument("--changes", type=Path, default=DEFAULT_CHANGES, help="the fragments folder")
    parser.add_argument("--changelog", type=Path, default=DEFAULT_CHANGELOG, help="the changelog file")
    args = parser.parse_args(argv)
    if not args.check and (args.release is None or args.date is None):
        parser.error("--release and --date are required unless --check is given")

    fragments, errors = read_fragments(args.changes)
    if errors:
        return _refuse(errors)
    if not fragments:
        print(NOTHING)
        return 0
    if args.check and args.release is None and args.date is None:
        print(f"{len(fragments)} fragment(s) to fold: {', '.join(fragment.name for fragment in fragments)}")
        return 1
    try:
        text = args.changelog.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        return _refuse([f"CHANGELOG.md could not be read ({type(error).__name__})"])
    errors = problems_with_release(text, args.release, args.date)
    if errors:
        return _refuse(errors)
    heading = f"## [{args.release}] - {args.date}"
    names = ", ".join(fragment.name for fragment in fragments)
    if args.check:
        print(f"would fold {len(fragments)} fragment(s) into {heading}: {names}")
        return 1
    try:
        args.changelog.write_bytes(fold_text(text, args.release, args.date, fragments).encode("utf-8"))
    except OSError as error:
        return _refuse([f"CHANGELOG.md could not be written ({type(error).__name__})"])
    failed = []
    for fragment in fragments:
        try:
            (args.changes / fragment.name).unlink()
        except OSError as error:
            failed.append(f"{fragment.name!a}: could not be removed ({type(error).__name__})")
    if failed:
        return _refuse(failed)
    print(f"folded {len(fragments)} fragment(s) into {heading}: {names}")
    return 0


def _refuse(errors: Sequence[str]) -> int:
    for error in errors:
        print(f"fold_changelog: {error}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
