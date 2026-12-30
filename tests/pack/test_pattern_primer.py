"""Feature: every story enters Draft with the right agentic plays already surfaced (the Pattern Primer).

The primer is a shared discipline (`shared/disciplines/pattern-primer.md`) with a playbook beside it: an
`INDEX.md` of signals and dispatch, and one file per play. Draft runs it once for a story, Investigate adds
the plays' After bullets to its checklist, and Tidy records a lesson when a During signal fired. The primer's
output is a handoff checked by the `pattern-primer` contract (see `test_validate_handoff_primer.py`).
The wiring is prompt text, so these tests pin a distinctive fragment of each insertion: a failure names the
file and says the rule is pinned, so change the test together with the rule.

Acceptance criteria
- Given a story entering Draft, when it is planned, then the primer surfaces at most 3 plays and their Before
  bullets land in the spec's Notes.
- Given the primer hands off, then the handoff passes the `pattern-primer` contract and `unmatched` is a valid
  answer.
- Given a story reaching Investigate, then the plays' After bullets are rows of its checklist.
- Given Tidy closes the story and a play's During signal fired, then the lesson is recorded.
- Given the pack is public, then no ported file holds a machine path, a ticket key or a character outside
  ASCII. Names of people, private repositories and private tools are checked by the repository's denylist
  scan (`tests/test_no_pii.py`), whose list lives in CI and not in this repository.
"""

from __future__ import annotations

import json
import re

import pytest

from aididit._pack import PACK_DIR
from tests.pack import primer_index as index

DISCIPLINE = "shared/disciplines/pattern-primer.md"
DRAFT = "stages/draft/speckit.aididit.draft.md"
INVESTIGATE = "stages/investigate/speckit.aididit.investigate.md"
TIDY = "stages/tidy/speckit.aididit.tidy.md"
CONTRACT = "contracts/pattern-primer.json"
PINNED = "the primer wiring is pinned: change the test with the rule"
PLAYS = (
    "agree-the-handshake",
    "aim-and-track",
    "ask-early",
    "brief-without-bias",
    "chain-the-steps",
    "check-the-source",
    "connect-by-protocol",
    "explore-before-exploit",
    "fan-out-fan-in",
    "fence-the-risk",
    "learn-and-lock-in",
    "map-the-route",
    "measure-the-work",
    "plan-for-failure",
    "rank-the-work",
    "reuse-the-tools",
    "review-your-own",
    "show-the-reasoning",
    "sort-then-send",
    "spend-to-stakes",
    "split-the-crew",
    "write-it-down",
)
ROOT = PACK_DIR.parents[2]


def _text(rel: str) -> str:
    return (PACK_DIR / rel).read_text(encoding="utf-8")


def _pinned(rel: str, text: str, fragment: str) -> None:
    assert fragment in text, f"{rel}: {PINNED} ({fragment!r})"


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    following = text.find("\n## ", start + len(heading))
    return text[start : following if following != -1 else len(text)]


# -- the wiring: Draft, Investigate and Tidy ---------------------------------------------------------------
def test_draft_primes_the_story_with_at_most_three_plays_and_lands_the_before_bullets_in_the_notes():
    phase1 = _section(_text(DRAFT), "## Phase 1")

    _pinned(DRAFT, phase1, "- **Prime the story.**")
    _pinned(
        DRAFT,
        phase1,
        "`.specify/extensions/aididit/shared/disciplines/pattern-primer.md` once for this story",
    )
    _pinned(DRAFT, phase1, "at most 3 plays, or `unmatched`, which is a valid answer")
    _pinned(DRAFT, phase1, "Land each play's Before bullets (its `guard` list) in the spec's `## Notes`")
    _pinned(DRAFT, phase1, "its After bullets (`proof`) as acceptance rows to verify")


def test_draft_checks_the_primer_handoff_with_the_validator_before_it_uses_it():
    phase1 = _section(_text(DRAFT), "## Phase 1")

    _pinned(
        DRAFT, phase1, "validate-handoff.py --contract pattern-primer specs/<feature>/pattern-primer.json"
    )
    _pinned(DRAFT, phase1, "never use a handoff that fails")


def test_the_draft_load_map_names_the_discipline():
    load_map = _section(_text(DRAFT), "## Load-When Map")

    _pinned(DRAFT, load_map, "disciplines/pattern-primer.md")


def test_investigate_puts_the_after_bullets_in_its_review_checklist():
    phase = _section(_text(INVESTIGATE), "## Phase 1b")

    _pinned(INVESTIGATE, phase, "**Primed plays.**")
    _pinned(INVESTIGATE, phase, "each play's After bullets (its `proof` list")
    _pinned(INVESTIGATE, phase, "are rows of this checklist")
    _pinned(INVESTIGATE, phase, "A play whose `fallback` condition tripped is a finding")


def test_the_investigate_load_map_names_the_discipline():
    _pinned(INVESTIGATE, _section(_text(INVESTIGATE), "## Load-When Map"), "disciplines/pattern-primer.md")


def test_tidy_records_the_lesson_when_a_during_signal_fired():
    gather = _section(_text(TIDY), "## Step 0")

    _pinned(TIDY, gather, "`specs/<feature>/pattern-primer.json`")
    _pinned(TIDY, gather, "did a During signal (a `watch` bullet) fire in this lane")
    _pinned(TIDY, gather, "record the lesson as an action owned by `tidy`")
    _pinned(TIDY, gather, "if none did, record nothing")


def test_the_discipline_names_the_three_bullet_kinds_the_stages_use():
    text = _text(DISCIPLINE)

    _pinned(DISCIPLINE, text, "Before bullets")
    _pinned(DISCIPLINE, text, "During signals")
    _pinned(DISCIPLINE, text, "After bullets")
    _pinned(DISCIPLINE, text, "`guard`")
    _pinned(DISCIPLINE, text, "`watch`")
    _pinned(DISCIPLINE, text, "`proof`")
    _pinned(DISCIPLINE, text, "`unmatched`")
    _pinned(DISCIPLINE, text, "validate-handoff.py --contract pattern-primer")


# -- the discipline and its playbook are in the pack  ------------------------------------------------------
def test_the_discipline_the_index_and_every_play_are_in_the_pack():
    names = {path.stem for path in index.play_files()}

    assert (PACK_DIR / DISCIPLINE).is_file()
    assert (index.PLAYBOOK / "INDEX.md").is_file()
    assert names == set(PLAYS)


def test_the_discipline_names_the_files_it_loads_by_the_path_the_pack_installs_them_under():
    text = _text(DISCIPLINE)

    _pinned(DISCIPLINE, text, ".specify/extensions/aididit/shared/disciplines/pattern-primer/INDEX.md")
    _pinned(DISCIPLINE, text, ".specify/extensions/aididit/shared/disciplines/pattern-primer/plays/<name>.md")


@pytest.mark.parametrize("play", PLAYS)
def test_a_play_has_the_fixed_sections_in_order_and_known_signals_and_stations(play):
    path = index.plays_dir() / f"{play}.md"
    meta = index.front_matter(path)

    assert index.sections(path) == index.SECTIONS
    assert meta["name"] == play
    assert meta["family"] in index.FAMILIES
    assert meta["audience"] in ("both", "agents")
    assert meta["technique"]
    assert 2 <= len(meta["signals"]) <= 3
    assert set(meta["signals"]) <= set(index.SIGNALS)
    assert set(meta["stations"]) <= set(index.STATIONS)
    assert (meta["family"] == "agent-systems") == ("agent-design" in meta["signals"])


@pytest.mark.parametrize("play", PLAYS)
def test_a_plays_guard_signals_and_proof_are_lists_of_checkable_bullets(play):
    path = index.plays_dir() / f"{play}.md"

    for title in ("Guard", "Signals", "Proof"):
        bullets = index.section_bullets(path, title)
        assert bullets, f"{play}: {title} has no bullets"
        assert all(len(bullet) > 12 for bullet in bullets)


def test_the_index_is_what_the_plays_say():
    assert index.read(index.PLAYBOOK / "INDEX.md") == index.build_index()


def test_every_signal_has_a_play_that_answers_it():
    built = index.build_index()

    assert "(none)" not in built


def test_the_contracts_signal_names_are_the_indexs_signals():
    contract = json.loads(_text(CONTRACT))
    names = contract["fields"]["signals"]["items"]["fields"]["name"]["enum"]

    assert names == list(index.SIGNALS)


def test_the_contracts_stations_are_the_indexs_stations():
    contract = json.loads(_text(CONTRACT))

    assert contract["fields"]["station"]["enum"] == index.STATIONS


# -- the pack is public  -----------------------------------------------------------------------------------
# Names of people, private repositories and private tools are checked by the repository's denylist scan in
# `tests/test_no_pii.py`, whose list lives in CI and never in this repository: nothing here spells one out,
# and nothing here is a hash or an encoding of one. What needs no secret is checked here: a machine path, a
# ticket key and a character outside ASCII, in every file the primer ported.
MACHINE_PATH = re.compile(r"(?:\b[A-Za-z]:[\\/]|~/|/(?:home|Users)/)")
TICKET_KEY = re.compile(r"\b[A-Z][0-9A-Z]{1,9}-[0-9]+\b")


def _problems(text: str) -> list[str]:
    """What a ported file may not hold, found in `text`: a machine path, a ticket key, non-ASCII text."""
    found = []
    if MACHINE_PATH.search(text):
        found.append("a machine path")
    if TICKET_KEY.search(text):
        found.append("a ticket key")
    if not text.isascii():
        found.append("a non-ASCII character")
    return found


def _ported_files() -> list:
    files = [PACK_DIR / DISCIPLINE, PACK_DIR / CONTRACT, index.PLAYBOOK / "INDEX.md", *index.play_files()]
    return [path for path in files if path.exists()]


def test_the_ported_files_exist_for_the_safety_scan_to_read():
    assert len(_ported_files()) == len(PLAYS) + 3


def test_no_ported_file_holds_a_machine_path_a_ticket_key_or_a_non_ascii_character():
    found = [
        (path.name, hit) for path in _ported_files() for hit in _problems(path.read_text(encoding="utf-8"))
    ]

    assert found == []


# Every sample is built from pieces so that this file does not hold a path, a key or a name of its own.
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("~/notes", ["a machine path"]),
        ("see /" + "home/someone", ["a machine path"]),
        ("a folder under /" + "Users/someone", ["a machine path"]),
        ("C:" + "\\" + "work", ["a machine path"]),
        ("D:" + "/" + "work", ["a machine path"]),
        ("ticket " + "AB" + "-" + "12", ["a ticket key"]),
        ("caf" + chr(0xE9), ["a non-ASCII character"]),
        (
            "~/x " + "AB" + "-" + "12 " + chr(0xE9),
            ["a machine path", "a ticket key", "a non-ASCII character"],
        ),
    ],
    ids=[
        "a tilde path",
        "a home folder",
        "a users folder",
        "a drive path with a backslash",
        "a drive path with a slash",
        "a ticket key",
        "a non-ASCII character",
        "all three",
    ],
)
def test_the_safety_scan_finds_a_machine_path_a_ticket_key_and_a_non_ascii_character(text, expected):
    assert _problems(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "see docs/notes.md and src/pack/x.py",
        "https://example.com/a",
        "a ratio of 3:1 and a version v1-2",
        "a range of 10-20 and a lower-case v1-2",
        "",
    ],
    ids=["relative paths", "a url", "a ratio", "a range with a dash", "nothing"],
)
def test_the_safety_scan_leaves_ordinary_text_alone(text):
    assert _problems(text) == []


def test_the_docs_say_what_the_safety_test_checks_and_who_catches_private_names():
    docs = (ROOT / "docs" / "pattern-primer.md").read_text(encoding="utf-8")
    flat = " ".join(docs.split())

    assert "a test fails on a machine path, a ticket key or a non-ASCII character in any ported file" in flat
    assert (
        "private names are caught by the repository-wide private-term scan (`tests/test_no_pii.py`)" in flat
    )
    assert "a name, a path or a tool of one setup" not in flat


# -- the credit: the technique labels follow a published book, and the pack says so --------------------------
CREDIT_ENTRY = '<a id="gulli"></a>**[gulli]** Gulli, A. *Agentic Design Patterns*. Springer.'
CREDIT_LEAD = "The technique labels follow [Gulli]("
CREDIT_TAIL = "the signal model, the play structure, the contract and the stage wiring are this pack's own."
SOURCES = ROOT / "docs" / "sources.md"


def test_the_sources_page_holds_the_credit_entry_with_no_year():
    page = " ".join(SOURCES.read_text(encoding="utf-8").split())

    assert CREDIT_ENTRY in page
    assert re.search(r"\*Agentic Design Patterns\*\. Springer\.", page)


DISCIPLINE_CREDIT = (
    "The technique labels follow Gulli, *Agentic Design Patterns* (Springer), listed in the repository's "
    "docs/sources.md. The signal model, the play structure, the contract and the stage wiring are this "
    "pack's own."
)


def test_the_docs_page_links_the_book_and_says_what_is_the_packs_own():
    path = ROOT / "docs" / "pattern-primer.md"
    text = " ".join(path.read_text(encoding="utf-8").split())

    assert f"{CREDIT_LEAD}sources.md#gulli); {CREDIT_TAIL}" in text
    assert (path.parent / "sources.md").resolve() == SOURCES.resolve()


def test_the_discipline_credits_the_book_in_plain_text_and_says_what_is_the_packs_own():
    text = " ".join((PACK_DIR / DISCIPLINE).read_text(encoding="utf-8").split())

    assert DISCIPLINE_CREDIT in text


def _docs_links(text: str) -> list[str]:
    """The relative links out of the pack that `text` holds: a `](../` link or a `docs/sources.md#` anchor."""
    return [fragment for fragment in ("](../", "docs/sources.md#") if fragment in text]


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("see [the list](../../docs/sources.md#gulli)", ["](../", "docs/sources.md#"]),
        ("see [a page](../other.md)", ["](../"]),
        ("see docs/sources.md#gulli", ["docs/sources.md#"]),
        ("listed in the repository's docs/sources.md.", []),
        ("a link [here](plays/x.md) inside the pack", []),
    ],
    ids=["both", "a parent link", "an anchor", "plain text", "a link inside the pack"],
)
def test_the_docs_link_search_finds_a_parent_link_and_an_anchor_and_leaves_plain_text_alone(text, found):
    assert _docs_links(text) == found


def test_no_discipline_file_holds_a_relative_link_to_docs():
    found = [
        path.name
        for path in sorted((PACK_DIR / "shared" / "disciplines").rglob("*.md"))
        if _docs_links(path.read_text(encoding="utf-8"))
    ]

    assert found == []


def test_the_play_that_draws_on_public_writing_says_so_once_without_naming_anyone():
    text = " ".join((ROOT / "docs" / "pattern-primer.md").read_text(encoding="utf-8").split())

    assert (
        "`brief-without-bias` play draws on public writing on context engineering and anchoring research"
        in text
    )
