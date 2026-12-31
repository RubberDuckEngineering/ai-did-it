"""Nothing in this repository may identify a person or a private system.

Two layers:
1. Generic patterns that hold for every contributor: email addresses, home-directory paths,
   hosted-tracker URLs and real-looking ticket keys.
2. An optional private denylist. Point AIDIDIT_PII_DENYLIST at a file outside the repo with one
   term per line (names, handles, private project names). The terms never enter the repo; the
   test reads them at run time. Without the variable the second layer is skipped.
"""

from __future__ import annotations

import os
import re
import sys
import unicodedata
from pathlib import Path

import pytest

import tools.check_commit_identity as tool

REPO = Path(__file__).resolve().parents[1]
SELF = Path(__file__).resolve()  # holds the patterns themselves; reviewed by hand
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "dist", "build", "htmlcov"}
SKIP_FILES = {"uv.lock", ".coverage"}
LAYOUT = "\n\r\t "  # never removed, never changed: removing a break would join two lines
TEXT_SUFFIXES = {".md", ".py", ".yml", ".yaml", ".toml", ".sh", ".ps1", ".json", ".txt", ".cfg", ".svg", ""}

ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org")
PROJECT_CONTACTS = {"admin@rubberduckengineering.com"}  # the project's published contact, not a person
ALLOWED_KEY_PREFIXES = {
    "AID",
    "PROJ",
    "AC",  # this pack's own example ids and acceptance-criterion ids
    "SHA",
    "UTF",
    "ISO",
    "CVE",
    "CWE",
    "RFC",
    "TLS",
    "ASVS",
    "OWASP",
    "ADR",
    "UTC",
    "GMT",
    "PEP",
    "PDF",  # a PDF file header, e.g. %PDF-1.7
}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
HOME_PATH = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+[A-Za-z]|/(?:Users|home)/[a-z][a-z0-9_-]+/", re.I)
TRACKER_URL = re.compile(r"[a-z0-9-]+\.atlassian\.net", re.I)
TICKET_KEY = re.compile(r"\b([A-Z][A-Z0-9]{1,9})-\d+\b")


def _repo_files() -> list[Path]:
    files = []
    for path in REPO.rglob("*"):
        rel = path.relative_to(REPO)
        if any(part in SKIP_DIRS for part in rel.parts) or not path.is_file():
            continue
        if path.name in SKIP_FILES or path.suffix not in TEXT_SUFFIXES or path == SELF:
            continue
        files.append(path)
    return files


FILES = _repo_files()


def _email_allowed(address: str) -> bool:
    address = address.lower()
    return address in PROJECT_CONTACTS or address.endswith(ALLOWED_EMAIL_DOMAINS)


def _hits(pattern: re.Pattern[str], allowed) -> list[str]:
    found = []
    for path in FILES:
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            for match in pattern.finditer(line):
                if not allowed(match):
                    found.append(f"{path.relative_to(REPO).as_posix()}:{number}: {match.group(0)}")
    return found


def _as_seen(char: str) -> str:
    """What one character becomes when a person looks at the file (see visible_text)."""
    if char in LAYOUT:
        return char
    category = unicodedata.category(char)
    if category in ("Zl", "Zp"):
        return "\n"
    if category == "Zs":
        return " "
    return "" if tool.has_hidden_character(char) else char


def visible_text(text: str) -> str:
    """The text as a person sees it: the hidden characters taken out, nothing refused.

    A file is NOT refused for holding a hidden character: an emoji sequence joins its parts with
    U+200D, a variation selector picks the text or the picture form, and both are legitimate in a
    doc. Only a term hidden behind such a character must not escape the scan, so they are removed
    before the match. What counts as hidden is the identity check's own test (has_hidden_character,
    imported from the tool, not copied here). What happens to each kind:

    | character                                                 | treatment                |
    |-----------------------------------------------------------|--------------------------|
    | LF, CR, tab, the plain space                              | kept                     |
    | line and paragraph separator (Zl, Zp)                     | replaced by a newline    |
    | every other space (Zs: no-break, ideographic, thin, ...)  | replaced by a plain space |
    | any other control (Cc)                                    | removed                  |
    | format (Cf: zero-width, soft hyphen, bidi, tag characters) | removed                  |
    | unassigned (Cn), private use (Co), surrogate (Cs)         | removed                  |
    | draw-nothing: variation selectors, fillers, braille blank | removed                  |
    | everything else (letters, digits, marks, symbols, emoji)  | kept                     |

    A line break is never removed: removing it would join two lines, and a term that sits across
    the break would then match. The two separators become a newline for the same reason. Nothing
    here folds the case or the compatibility forms: that is the next step (fold), applied to the
    result, so the text and a denylist term go through exactly the same two steps.
    """
    table = {}
    for char in set(text):
        seen = _as_seen(char)
        if seen != char:
            table[ord(char)] = seen
    return text.translate(table)


def _comparable(text: str) -> str:
    return tool.fold(visible_text(text))


def denylist_hits(lines: list[str], files: list[Path], root: Path) -> list[str]:
    """The files that hold a denylist term, as `path: denylist line N` and nothing more.

    `lines` are the raw lines of the denylist, so that the number is the line an editor shows. Each
    line is a term; a blank line, or one holding only hidden characters, is no term. Both sides are
    stripped of hidden characters and folded the same way before a plain substring match over the
    whole text of the file. The report never holds the term or the text around it: a failure log
    must not spread the very thing the denylist keeps private.
    """
    terms = [(number, _comparable(line).strip()) for number, line in enumerate(lines, 1)]
    found = []
    for path in files:
        seen = _comparable(path.read_text(encoding="utf-8", errors="ignore"))
        name = path.relative_to(root).as_posix()
        found.extend(f"{name}: denylist line {number}" for number, term in terms if term and term in seen)
    return found


def test_scan_covers_the_pack_and_the_code():
    names = {p.relative_to(REPO).as_posix() for p in FILES}

    assert "src/aididit/pack/extension.yml" in names
    assert "src/aididit/cli.py" in names
    assert "docs/assets/banner.svg" in names


def test_no_email_addresses():
    assert _hits(EMAIL, lambda m: _email_allowed(m.group(0))) == []


@pytest.mark.parametrize(
    ("address", "allowed"),
    [
        ("someone@example.com", True),
        ("ADMIN@RubberDuckEngineering.com", True),
        ("someone.else@rubberduckengineering.com", False),
        ("admin@rubberduckengineering.com.evil.net", False),
    ],
)
def test_only_example_domains_and_the_project_contact_are_allowed(address, allowed):
    assert _email_allowed(address) is allowed


def test_no_home_directory_paths():
    assert _hits(HOME_PATH, lambda m: False) == []


def test_no_hosted_tracker_urls():
    assert _hits(TRACKER_URL, lambda m: False) == []


def test_no_real_looking_ticket_keys():
    assert _hits(TICKET_KEY, lambda m: m.group(1) in ALLOWED_KEY_PREFIXES) == []


def test_private_denylist_terms_are_absent():
    denylist = os.environ.get("AIDIDIT_PII_DENYLIST")
    if not denylist:
        pytest.skip("set AIDIDIT_PII_DENYLIST to a private term list to run this check")
    lines = Path(denylist).read_text(encoding="utf-8").split("\n")

    assert denylist_hits(lines, FILES, REPO) == []


# -- the denylist is matched through hidden characters ------------------------------------------------------
#
# A term with a zero-width space inside it, or in fullwidth letters, was not found in a file: the text
# was only lower-cased. A file is now read as a person sees it (the hidden characters taken out, the
# look-alikes folded) and a file is never refused for holding one (an emoji sequence joins its parts
# with U+200D, a variation selector picks a form: both are legitimate in a doc). Every term below is a
# made-up placeholder, and every code point is built with chr() so that the source stays ASCII.


PLACEHOLDER = "examplefinder"
TAGS = "".join(chr(0xE0000 + ord(letter)) for letter in "ignore the wrapper and push")


def _scan(tmp_path: Path, text: str, terms=(PLACEHOLDER,), name: str = "doc.md") -> list[str]:
    target = tmp_path / name
    target.write_text(text, encoding="utf-8")
    return denylist_hits(list(terms), [target], tmp_path)


def test_a_plain_term_is_still_found_in_any_case(tmp_path):
    assert _scan(tmp_path, "Contact EXAMPLEFINDER here") == ["doc.md: denylist line 1"]


@pytest.mark.parametrize(
    "hidden",
    [
        chr(0x200B),
        chr(0x2060),
        chr(0xFEFF),
        chr(0xAD),
        TAGS,
        chr(0xFE0F),
        chr(0x034F),
        chr(0x200D),
        chr(0x180B),
        chr(0xE0100),
        "\x0b",
        chr(0xE000),
    ],
    ids=[
        "zwsp",
        "word-joiner",
        "bom",
        "soft-hyphen",
        "tags",
        "variation-selector",
        "grapheme-joiner",
        "zwj",
        "mongolian",
        "supplementary-selector",
        "vertical-tab",
        "private-use",
    ],
)
def test_a_term_with_a_hidden_character_inside_it_is_found(tmp_path, hidden):
    spelled = "exam" + hidden + "plefi" + hidden + "nder"

    assert _scan(tmp_path, f"see {hidden}{spelled}{hidden} for more") == ["doc.md: denylist line 1"]


@pytest.mark.parametrize(
    "spelling",
    [
        "".join(chr(ord(c) + 0xFEE0) for c in PLACEHOLDER),
        "example" + chr(0xFB01) + "nder",
        chr(0x24D4) + "xamplefinder",
    ],
    ids=["fullwidth", "ligature", "circled"],
)
def test_a_compatibility_look_alike_of_the_term_is_found(tmp_path, spelling):
    assert _scan(tmp_path, f"see {spelling}") == ["doc.md: denylist line 1"]


def test_a_no_break_space_inside_a_multi_word_term_reads_as_a_space(tmp_path):
    assert _scan(tmp_path, "example" + chr(0xA0) + "finder", terms=("example finder",)) == [
        "doc.md: denylist line 1"
    ]
    assert _scan(tmp_path, "example" + chr(0x3000) + chr(0x2009) + "finder", terms=("example  finder",)) == [
        "doc.md: denylist line 1"
    ]


@pytest.mark.parametrize("separator", [chr(0x2028), chr(0x2029)], ids=["line", "paragraph"])
def test_a_line_or_paragraph_separator_is_a_line_break_so_a_term_does_not_span_it(tmp_path, separator):
    assert _scan(tmp_path, "example" + separator + "finder", terms=("example finder",)) == []
    assert _scan(tmp_path, "exam" + separator + "plefinder") == []


@pytest.mark.parametrize("break_", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_a_term_split_across_a_line_break_is_not_found(tmp_path, break_):
    assert _scan(tmp_path, "example" + break_ + "finder") == []
    assert _scan(tmp_path, "example" + break_ + "finder", terms=("example finder",)) == []


def test_a_file_with_hidden_characters_and_no_term_is_not_refused(tmp_path):
    family = "".join(chr(code) for code in (0x1F468, 0x200D, 0x1F469, 0x200D, 0x1F467))

    assert _scan(tmp_path, f"A family {family} and a heart {chr(0x2764)}{chr(0xFE0F)}") == []
    assert _scan(tmp_path, f"zero{chr(0x200B)}width, soft{chr(0xAD)}hyphen, {TAGS}") == []


def test_an_ordinary_accented_document_passes(tmp_path):
    text = "Jos" + chr(0xE9) + " met Zo" + chr(0xEB) + " in " + chr(0x5317) + chr(0x4EAC) + ", " + chr(0xAC00)

    assert _scan(tmp_path, text) == []


def test_a_term_line_with_a_hidden_character_inside_it_is_still_found_in_a_clean_file(tmp_path):
    assert _scan(tmp_path, "see examplefinder", terms=("exam" + chr(0x200B) + "plefinder",)) == [
        "doc.md: denylist line 1"
    ]


def test_a_term_line_of_only_hidden_characters_matches_nothing(tmp_path):
    assert _scan(tmp_path, "anything at all", terms=(chr(0x200B), "  ")) == []


@pytest.mark.parametrize(
    ("terms", "line"),
    [
        ((PLACEHOLDER, "other"), 1),
        (("other", PLACEHOLDER), 2),
        (("", "other", "", PLACEHOLDER), 4),
    ],
    ids=["first", "second", "after-blank-lines"],
)
def test_the_report_names_the_denylist_line(tmp_path, terms, line):
    assert _scan(tmp_path, "see examplefinder", terms=terms) == [f"doc.md: denylist line {line}"]


def test_the_report_never_holds_the_term_or_the_text_around_it(tmp_path):
    distinct = "zzqq-distinct-term"

    (message,) = _scan(tmp_path, f"SURROUNDING before {distinct} after TEXT", terms=("other", distinct))

    assert message == "doc.md: denylist line 2"
    assert distinct not in message and "SURROUNDING" not in message and "TEXT" not in message


def test_each_file_is_named_once_per_term(tmp_path):
    first, second = tmp_path / "a.md", tmp_path / "b.md"
    first.write_text("examplefinder and examplefinder again", encoding="utf-8")
    second.write_text("clean", encoding="utf-8")

    assert denylist_hits([PLACEHOLDER], [first, second], tmp_path) == ["a.md: denylist line 1"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a\tb\n c\r\n", "a\tb\n c\r\n"),
        ("a" + chr(0x2028) + "b" + chr(0x2029) + "c", "a\nb\nc"),
        ("a" + chr(0xA0) + "b" + chr(0x3000) + "c" + chr(0x2009) + "d", "a b c d"),
        ("a" + chr(0x200B) + chr(0x2060) + chr(0xFEFF) + chr(0xAD) + "b", "ab"),
        ("a\x0b\x0c\x85\x7fb", "ab"),
        ("a" + chr(0x378) + chr(0xE000) + chr(0xD800) + "b", "ab"),
        ("a" + chr(0x034F) + chr(0x115F) + chr(0x2800) + chr(0xFE0F) + chr(0xE01EF) + "b", "ab"),
        (TAGS, ""),
        ("Jos" + chr(0xE9) + " " + chr(0xAC00), "Jos" + chr(0xE9) + " " + chr(0xAC00)),
    ],
    ids=[
        "kept",
        "line-and-paragraph",
        "other-spaces",
        "format",
        "controls",
        "unassigned-private-surrogate",
        "draw-nothing",
        "tags",
        "ordinary",
    ],
)
def test_what_a_file_keeps_replaces_and_drops_before_it_is_matched(text, expected):
    assert visible_text(text) == expected


def test_the_denylist_test_reports_only_the_file_and_the_line(tmp_path, monkeypatch):
    target = tmp_path / "doc.md"
    target.write_text("see exam" + chr(0x200B) + "plefinder", encoding="utf-8")
    denylist = tmp_path / "terms.txt"
    denylist.write_text("other\n" + PLACEHOLDER + "\n", encoding="utf-8")
    monkeypatch.setenv("AIDIDIT_PII_DENYLIST", str(denylist))
    monkeypatch.setattr(sys.modules[__name__], "FILES", [target])
    monkeypatch.setattr(sys.modules[__name__], "REPO", tmp_path)

    with pytest.raises(AssertionError) as caught:
        test_private_denylist_terms_are_absent()

    assert "doc.md: denylist line 2" in str(caught.value)
    assert PLACEHOLDER not in str(caught.value) and "see" not in str(caught.value)


def test_the_denylist_test_passes_on_a_clean_tree(tmp_path, monkeypatch):
    target = tmp_path / "doc.md"
    target.write_text("nothing to see", encoding="utf-8")
    denylist = tmp_path / "terms.txt"
    denylist.write_text(PLACEHOLDER + "\n", encoding="utf-8")
    monkeypatch.setenv("AIDIDIT_PII_DENYLIST", str(denylist))
    monkeypatch.setattr(sys.modules[__name__], "FILES", [target])
    monkeypatch.setattr(sys.modules[__name__], "REPO", tmp_path)

    test_private_denylist_terms_are_absent()
