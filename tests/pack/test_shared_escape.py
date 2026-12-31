"""Feature: one escape rule for the text a pack script prints, one table for every script that uses it.

Text a worker, a remote or the file system chose (a log line, a branch, a lane folder, a file name, a handoff
key) is shown through `neutralise`, which lives in `push-branch.py`; `peek-lane.py`, `validate-handoff.py`,
`set-aside.py`, `resume-scan.py` and `rebuild-lanes.py` load it from there. Two hand-written copies had
drifted (the first list missed the invisible tag characters; `peek-lane.py` still lacked U+180F, the last of
the Mongolian free variation selectors), so there is no copy left.

Acceptance criteria
- Given a script that prints text a worker chose, when it prints it, then it goes through the shared helper.
- Given the helper, when its escape rule changes, then THIS table, run over every script that uses the helper,
  is the one place that says what each class of character becomes.
- The rule is category-based: control except tab, format, unassigned, private use, surrogate, line and
  paragraph separator, every space but the plain one, `<`, `>`, backslash, the angle-bracket look-alikes and
  the characters that draw nothing; `\\xNN` below 0x100, `\\uNNNN` in the BMP, `\\UNNNNNNNN` above it.

Characters are spelled as code points, never typed, so no row can hide in this file.
"""

from __future__ import annotations

import importlib.util

import pytest

from aididit._pack import PACK_DIR

SCRIPTS = PACK_DIR / "scripts"
# every script that prints text a worker chose through the shared helper (`neutralise`)
SCRIPTS_USING_THE_HELPER = [
    "push-branch",
    "peek-lane",
    "summarise-lanes",
    "validate-handoff",
    "set-aside",
    "resume-scan",
    "rebuild-lanes",
]


def load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"aididit.pack.scripts.{name.replace('-', '_')}", SCRIPTS / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module", params=SCRIPTS_USING_THE_HELPER)
def neutralise(request):
    return load(request.param).neutralise


def shown(code: int) -> str:
    """What the rule says a character of this code point becomes."""
    if code < 0x100:
        return f"\\x{code:02x}"
    return f"\\u{code:04x}" if code < 0x10000 else f"\\U{code:08x}"


# -- characters that become an escape: (id, code points) -------------------------------------------
ESCAPED = [
    ("tag-characters", [0xE0001, 0xE0020, 0xE0041, 0xE007F]),
    (
        "bidi-controls",
        [0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069, 0x200E, 0x200F],
    ),
    ("zero-width", [0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0x00AD]),
    ("mongolian-free-variation-selectors", [0x180B, 0x180C, 0x180D, 0x180E, 0x180F]),
    ("variation-selectors", [0xFE00, 0xFE0E, 0xFE0F, 0xE0100, 0xE01EF]),
    ("unassigned", [0xFFFE, 0xFFFF, 0x0378, 0x10FFFF]),
    ("private-use", [0xE000, 0xF8FF, 0xF0000, 0x10FFFD]),
    ("lone-surrogates", [0xD800, 0xDBFF, 0xDC00, 0xDFFF]),
    ("line-and-paragraph-separators", [0x2028, 0x2029, 0x0085]),
    ("every-space-but-the-plain-one", [0xA0, 0x1680, 0x2000, 0x2003, 0x2009, 0x200A, 0x202F, 0x205F, 0x3000]),
    ("controls", [0x00, 0x01, 0x07, 0x08, 0x0A, 0x0B, 0x0C, 0x1B, 0x1F, 0x7F, 0x80, 0x9F]),
    ("angle-brackets", [0x3C, 0x3E]),
    (
        "angle-bracket-look-alikes",
        [0x2039, 0x203A, 0x2329, 0x232A, 0x27E8, 0x27E9, 0x3008, 0x3009, 0xFE64, 0xFE65, 0xFF1C, 0xFF1E],
    ),
    ("replacement-character", [0xFFFD]),
    ("characters-that-draw-nothing", [0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x2800, 0x3164, 0xFFA0]),
]
ESCAPED_ROWS = [pytest.param(code, id=f"{name}-{code:04x}") for name, codes in ESCAPED for code in codes]


@pytest.mark.parametrize("code", ESCAPED_ROWS)
def test_the_character_becomes_a_visible_escape_in_every_script(neutralise, code):
    assert neutralise("a" + chr(code) + "b") == "a" + shown(code) + "b"


def test_the_last_mongolian_free_variation_selector_is_escaped_in_every_script(neutralise):
    assert neutralise(chr(0x180F)) == "\\u180f"


# -- the fixed escapes -----------------------------------------------------------------------------


def test_the_backslash_becomes_two_backslashes_so_an_escape_in_the_output_is_always_ours(neutralise):
    assert neutralise("a\\b") == "a\\\\b"
    assert neutralise("\\x41") == "\\\\x41"


def test_a_carriage_return_becomes_backslash_r_and_a_line_feed_becomes_x0a(neutralise):
    assert neutralise("a\rb\nc") == "a\\rb\\x0ac"


def test_a_tab_the_plain_space_and_plain_text_pass_unchanged(neutralise):
    assert neutralise("a\tb c") == "a\tb c"
    assert neutralise("crash/aid-4_x.y+z:1@2") == "crash/aid-4_x.y+z:1@2"


# -- characters that stay as they are --------------------------------------------------------------
KEPT = [
    ("latin-letter-with-accent", 0x00E9),
    ("greek-letter", 0x03B1),
    ("cjk-letter", 0x4E2D),
    ("combining-accent", 0x0301),
    ("emoji", 0x1F600),
    ("digit-zero", 0x30),
    ("hyphen", 0x2D),
    ("en-dash", 0x2013),
    ("euro-sign", 0x20AC),
    ("middle-dot", 0xB7),
]


@pytest.mark.parametrize("code", [pytest.param(code, id=name) for name, code in KEPT])
def test_a_visible_character_is_left_as_written(neutralise, code):
    assert neutralise("a" + chr(code) + "b") == "a" + chr(code) + "b"


# -- the whole rule at once, and the cut -----------------------------------------------------------


def test_every_escaped_character_in_one_string_is_escaped_one_by_one(neutralise):
    codes = [code for _, codes in ESCAPED for code in codes]

    assert neutralise("".join(chr(code) for code in codes)) == "".join(shown(code) for code in codes)


def test_text_over_500_characters_is_cut_before_escaping_and_says_so(neutralise):
    assert neutralise("a" * 500) == "a" * 500
    assert neutralise("a" * 501) == "a" * 500 + "...[cut]"
    assert neutralise("a" * 499 + chr(0x202E) + "b") == "a" * 499 + "\\u202e" + "...[cut]"


def test_empty_text_stays_empty(neutralise):
    assert neutralise("") == ""


# -- one rule, not six -----------------------------------------------------------------------------


def test_every_script_escapes_every_code_point_the_same_way_as_push_branch():
    home = load("push-branch").neutralise
    others = [load(name).neutralise for name in SCRIPTS_USING_THE_HELPER if name != "push-branch"]
    sample = [chr(code) for code in range(0x300)] + [chr(code) for _, codes in ESCAPED for code in codes]
    sample += [chr(code) for code in range(0x1800, 0x1820)] + [chr(code) for code in range(0x2000, 0x2070)]

    for character in sample:
        assert {other(character) for other in others} == {home(character)}, hex(ord(character))
