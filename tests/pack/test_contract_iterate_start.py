"""Feature: the pack tells Iterate to look at the tree before it does anything else.

`scripts/set-aside.py` decides what a dirty tree means (tests/pack/test_set_aside.py and
tests/pack/test_iterate_start_check.py). The Iterate prompt decides when the check runs, and the lane contract
names the one exception to "START is the first action". These tests keep the prose and the script in
agreement, so a moved step or a renamed answer fails here instead of letting leftovers into a task commit.

Acceptance criteria
- Given Iterate's Step 0, when it is read, then the tree check is item 6, after the branch and handoff are
  known, before Step 1, and before the start push in Phase 1.
- Given the check's answers, when the prompt is read, then each exit code says what to do, and a stop writes
  no START and prints names and status codes, never contents.
- Given the lane contract, when its Link start rule is read, then it names Iterate's check as the exception
  and says why, and what a second crash of the same run does.
"""

from __future__ import annotations

import importlib.util
import re
import shlex

from aididit._pack import PACK_DIR

ITERATE = "stages/iterate/speckit.aididit.iterate.md"
CONTRACT = "shared/lane-contract.md"
GUIDE = PACK_DIR.parents[2] / "docs" / "board-and-lanes.md"
COMMAND = re.compile(r"python \.specify/extensions/aididit/scripts/set-aside\.py ([^\n`]+)")


def _text(rel: str) -> str:
    return (PACK_DIR / rel).read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    level = heading.split(" ", 1)[0]
    following = re.search(rf"^{level} ", text[start + len(heading) :], re.M)
    return text[start : start + len(heading) + following.start()] if following else text[start:]


def _item6() -> str:
    step0 = _section(_text(ITERATE), "## Step 0 — Prerequisites and Context")
    return step0[step0.index("6. **Tree check, before anything is written.**") :]


def test_the_tree_check_is_item_6_of_step_0_before_step_1_and_before_the_start_push():
    text = _text(ITERATE)
    step0 = _section(text, "## Step 0 — Prerequisites and Context")

    assert step0.index("5. **Lane or direct**") < step0.index(
        "6. **Tree check, before anything is written.**"
    )
    assert text.index("6. **Tree check") < text.index("## Step 1 — Diagnose Intent")
    assert text.index("6. **Tree check") < text.index("**Before the first task, push once.**")
    item = _item6()
    assert "before the start push in Phase 1" in item
    assert "before the `START` entry" in item


def test_the_command_in_item_6_names_the_lane_the_ledger_the_board_and_the_branch():
    [argv] = [shlex.split(re.sub(r"<[^>]+>", "x", m)) for m in COMMAND.findall(_item6())]
    spec = importlib.util.spec_from_file_location(
        "aididit.pack.scripts.set_aside", PACK_DIR / "scripts/set-aside.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    parsed = module._parser().parse_args(argv)

    assert parsed.lane and parsed.ledger and parsed.board and parsed.branch
    assert str(parsed.repo) == "."


def test_item_6_says_what_to_do_with_every_answer():
    item = _item6()

    for row in ("| `0` | `CLEAN` |", "| `0` | `SETASIDE branch=crash/... pushed=yes` or `pushed=pending` |"):
        assert row in item
    assert re.search(
        r"\| `3` \| `STOP <reason>` and a line per changed path \| \*\*Stop and ask the human\.\*\*", item
    )
    assert re.search(r"\| `4` \| `SETASIDE \.\.\. pushed=no` \| \*\*Hard halt\.\*\*", item)
    assert item.count("Write no `START`") == 2
    assert "never a file's contents" in item
    assert "nothing is moved or committed" in item
    assert "carry on, the per-task push retries it" in item


def test_the_lane_contract_names_the_exception_and_what_a_second_crash_does():
    link_start = _text(CONTRACT)
    link_start = link_start[link_start.index("**Link start.**") :].split("\n\n", 1)[0]

    assert "**One exception: Iterate's tree check.**" in link_start
    assert "before it appends `START`" in link_start
    assert "read as cut off twice" in link_start
    assert "leaves no `START`" in link_start
    assert "the scan reads cut-off 2 and asks" in link_start


def test_the_failure_modes_and_the_self_check_cover_the_check():
    text = _text(ITERATE)
    failures = _section(text, "## Failure Modes")
    check = _section(text, "## Self-Check Before Handoff")

    assert "| Step 0 item 6: `set-aside.py` exits `3` or `4` |" in failures
    assert "write no `START`" in failures
    assert "Step 0 item 6 ran first: before `START` and before the start push" in check


def test_the_guide_explains_the_start_check_in_one_place():
    guide = GUIDE.read_text(encoding="utf-8")
    section = guide[guide.index("**Iterate looks at the tree when it starts.**") :].split("\n\n", 1)[0]

    for phrase in ("before it writes its `START` entry", "before its first push", "never a file's contents"):
        assert phrase in section
    assert "A clean tree changes nothing" in section
