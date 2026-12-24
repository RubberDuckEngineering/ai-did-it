"""Feature: a panel member's head says what the voter is, an AI persona and never the author.

A head that opens "You are <name>" asks a model to speak as a real, named person. In a Tidy panel the
personas named after authors refused to vote under it, and the wording contradicted the run's own label
(AI personas reasoning from each author's published pages, not the authors' own views). The head and
the label now say the same thing about who is voting, and this test fails on the old form.

Acceptance criteria
- Given the member prompt template, when a head is built from it for any practitioner on the default
  panel, then its first line names the voter as an AI persona reasoning from that author's published
  pages, as a lens, and never as the author.
- Given the member prompt and the persona label, when both are read, then they say the same thing about
  who is voting.
- Given any text the pack ships, when a line opens "You are <a named practitioner>" or the placeholder
  for one, then the test fails; "You are not <name>" is the one allowed form.
"""

from __future__ import annotations

import re

from aididit._pack import PACK_DIR

PANEL = PACK_DIR / "shared" / "practitioner-panel.md"
LABEL = "AI personas reasoning from each author's published pages, not the authors' own views"

MEMBER_PROMPT = re.compile(r"### Member prompt[^\n]*\n\n```text\n(.*?)```", re.S)
PRACTITIONER_ROW = re.compile(r"^\| ([A-Z][^|]*?) \| [^|]+ \| [^|]+ \|$", re.M)


def _text() -> str:
    return PANEL.read_text(encoding="utf-8")


def _practitioners() -> list[str]:
    """The default panel, read from the template's own table so a new member is covered at once."""
    table = _text().split("## 1. Members and Seed Sources", 1)[1].split("\n---\n", 1)[0]
    return [name for name in PRACTITIONER_ROW.findall(table) if name != "Practitioner"]


def _head(name: str) -> str:
    """The first paragraph of the member prompt, built for one practitioner."""
    prompt = MEMBER_PROMPT.search(_text())
    assert prompt, "the member prompt block moved: update this test with it"
    first = prompt.group(1).split("\n\n", 1)[0]
    return " ".join(first.split()).replace("{PRACTITIONER}", name)


def _opening_as_the_author(names: list[str]) -> re.Pattern[str]:
    named = "|".join(re.escape(n) for n in [*names, r"{PRACTITIONER}", "<name>"])
    return re.compile(rf"^\s*(?:>\s*)?(?:\"|`)?You are (?:{named})(?!\w)", re.M)


def test_the_default_panel_is_found_so_the_checks_below_have_someone_to_check():
    assert len(_practitioners()) >= 5


def test_every_head_opens_as_an_ai_persona_reasoning_from_the_authors_published_pages():
    for name in _practitioners():
        head = _head(name)
        opening = f"You are an AI persona reasoning from {name}'s published pages, as a lens."
        assert head.startswith(opening), name
        assert not re.match(rf"You are {re.escape(name)}\b", head), name


def test_the_head_never_presents_the_persona_as_the_authors_view_or_vote_and_is_neutral_on_gender():
    head = _head("Kent Beck")
    assert "never presented as their view or vote" in head
    assert not re.search(r"\b(?:his|her|him|he|she)\b", head, re.I)


def test_the_head_and_the_persona_label_say_the_same_thing_about_who_is_voting():
    text = _text()
    head = _head("Kent Beck")
    assert LABEL in text
    assert "published pages" in head
    assert "published pages" in LABEL
    assert "AI persona" in head
    assert "AI personas" in LABEL
    assert "their view or vote" in head
    assert "not the authors' own views" in LABEL


def test_every_decision_record_carries_the_label():
    record = _text().split("### Decision record", 1)[1]
    assert LABEL in record.split("| Member |", 1)[0]


def test_the_old_head_form_is_caught_and_the_new_one_is_not():
    opening = _opening_as_the_author(_practitioners())
    old_placeholder = "You are {PRACTITIONER}. Rule on the decision below through your own methodology,"
    old_named = "You are Martin Fowler. Rule on the decision below."
    new = "You are an AI persona reasoning from Martin Fowler's published pages, as a lens."
    assert opening.search(old_placeholder)
    assert opening.search(old_named)
    assert opening.search(f"```text\n{old_placeholder}")
    assert not opening.search(new)
    assert not opening.search("You are not Martin Fowler, and you never claim his agreement.")


def test_nothing_the_pack_ships_opens_as_a_named_author():
    opening = _opening_as_the_author(_practitioners())
    offenders = [
        f"{path.relative_to(PACK_DIR).as_posix()}: {match.group(0).strip()}"
        for path in sorted(PACK_DIR.rglob("*.md"))
        for match in opening.finditer(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []
