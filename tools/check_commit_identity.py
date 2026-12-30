"""Fail when a commit's author or committer holds a term from the private denylist.

Usage: python -m tools.check_commit_identity --denylist PATH [--range REV] [--repo DIR]

A hit is reported by commit and field only. The output never repeats the term or the identity,
because in a public repository the CI log is as public as the commit.

The identity and each term are compared after NFKC and casefold, so a term in fullwidth, circled or
ligature letters is found. An identity (any author or committer name or email) that holds a hidden
or format character (a zero-width space, a soft hyphen, a tag character, a variation selector, a space
other than the plain one, a line separator, a control other than a tab, and the like) is refused with the
failing exit code and one fixed line for each such record, `commit identity holds a hidden character:
record N`: such a character inside a term hides it from any comparison, so the check does not guess. The
category tables are the running Python's: a character assigned in a newer Unicode counts as unassigned,
and is refused. A tab is let through, because git never keeps one in an identity.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

EXIT_CLEAN = 0
EXIT_LEAK = 1
EXIT_EMPTY_DENYLIST = 2
EXIT_UNREADABLE = EXIT_LEAK  # a log the check cannot read fails it, as a crash did and as a leak does
EXIT_HIDDEN = EXIT_LEAK  # an identity the check cannot compare fails it too
# What hides or draws nothing, by Unicode category (a tab is let through in has_hidden_character) ...
HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Cn", "Co", "Cs", "Zl", "Zp"})
# ... and the characters Unicode files under letters and marks that draw nothing: the combining grapheme
# joiner (U+034F), the Hangul fillers (U+115F, U+1160, U+3164, U+FFA0), the Khmer inherent vowels (U+17B4,
# U+17B5), the Mongolian variation selectors (U+180B to U+180F), the blank Braille cell (U+2800), the
# variation selectors (U+FE00 to U+FE0F) and the supplementary ones (U+E0100 to U+E01EF).
DRAW_NOTHING = frozenset(
    {
        0x034F,
        0x115F,
        0x1160,
        0x17B4,
        0x17B5,
        *range(0x180B, 0x1810),
        0x2800,
        0x3164,
        0xFFA0,
        *range(0xFE00, 0xFE10),
        *range(0xE0100, 0xE01F0),
    }
)
FIELD_SEPARATOR = "\x1f"
LOG_FORMAT = FIELD_SEPARATOR.join(["%H", "%an", "%ae", "%cn", "%ce"])
SHORT_SHA = 12


class Identity(NamedTuple):
    sha: str
    author_name: str
    author_email: str
    committer_name: str
    committer_email: str


FIELDS = {
    "author name": "author_name",
    "author email": "author_email",
    "committer name": "committer_name",
    "committer email": "committer_email",
}


def read_identities(repo: Path, rev_range: str) -> list[Identity]:
    log = subprocess.run(
        ["git", "log", f"--format={LOG_FORMAT}", rev_range, "--"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout
    return parse_identities(log)


class UnreadableLog(Exception):
    """A record of the log does not hold the expected fields. `number` counts the records from 1."""

    def __init__(self, number: int):
        super().__init__(number)
        self.number = number


def parse_identities(log: str) -> list[Identity]:
    """The identities in a `git log` of LOG_FORMAT. A record ends at a line feed and nowhere else: a name or
    an email may hold U+2028 and its kind, which `str.splitlines` would cut a record at. A record that does
    not hold exactly the expected fields (a name holding the field separator) raises UnreadableLog."""
    identities = []
    for number, record in enumerate((line for line in log.split("\n") if line), 1):
        fields = record.split(FIELD_SEPARATOR)
        if len(fields) != len(Identity._fields):
            raise UnreadableLog(number)
        identities.append(Identity(*fields))
    return identities


def has_hidden_character(text: str) -> bool:
    """Whether the text holds a character that hides or draws nothing: a control (a tab is allowed: git never
    keeps one in an identity), a format, unassigned (as this Python's tables see it), private-use or surrogate
    character, a line or paragraph separator, any space but the plain one, or one of the characters that
    Unicode files under letters or marks and that draw nothing."""
    for character in text:
        if character == "\t":
            continue
        category = unicodedata.category(character)
        if category in HIDDEN_CATEGORIES or (category == "Zs" and character != " "):
            return True
        if ord(character) in DRAW_NOTHING:
            return True
    return False


def fold(text: str) -> str:
    """The text as it is compared: compatibility forms (fullwidth, circled, ligature) by NFKC, then case."""
    return unicodedata.normalize("NFKC", text).casefold()


def find_leaks(identities: Sequence[Identity], terms: Sequence[str]) -> list[str]:
    leaks = []
    folded_terms = [(line, fold(term)) for line, term in enumerate(terms, 1)]
    for identity in identities:
        for label, attribute in FIELDS.items():
            value = fold(getattr(identity, attribute))
            for line, term in folded_terms:
                if term and term in value:
                    leaks.append(f"{identity.sha[:SHORT_SHA]} {label}: denylist line {line}")
    return leaks


def hidden_records(identities: Sequence[Identity]) -> list[int]:
    """The numbers (from 1) of the records with a hidden character in an author or committer name or email."""
    return [
        number
        for number, identity in enumerate(identities, 1)
        if any(has_hidden_character(getattr(identity, attribute)) for attribute in FIELDS.values())
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--denylist", type=Path, required=True, help="one private term per line")
    parser.add_argument("--range", default="HEAD", help="a git revision range (default: all of HEAD)")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)

    terms = [line.strip() for line in args.denylist.read_text(encoding="utf-8").splitlines()]
    if not any(terms):
        print("the denylist is empty: refusing to pass a check that compared nothing", file=sys.stderr)
        return EXIT_EMPTY_DENYLIST
    try:
        identities = read_identities(args.repo, args.range)
    except UnreadableLog as unreadable:
        # A fixed line: the record's number, nothing of the commit (the CI log of a public repo is public).
        print(
            f"unreadable commit log: record {unreadable.number} does not hold the expected fields",
            file=sys.stderr,
        )
        return EXIT_UNREADABLE
    hidden = hidden_records(identities)
    if hidden:
        # Fail closed. A zero-width character inside a term hides it from the comparison below, so an identity
        # that holds one is refused whether or not a term is found: one fixed line for each record, naming the
        # number and nothing of the commit.
        for number in hidden:
            print(f"commit identity holds a hidden character: record {number}", file=sys.stderr)
        return EXIT_HIDDEN
    leaks = find_leaks(identities, terms)
    for leak in leaks:
        print(leak, file=sys.stderr)
    noun = "commit" if len(identities) == 1 else "commits"
    print(f"checked {len(identities)} {noun}: {len(leaks)} identity leak(s)")
    return EXIT_LEAK if leaks else EXIT_CLEAN


if __name__ == "__main__":
    raise SystemExit(main())
