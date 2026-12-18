"""Feature: the pack tells Assemble and Iterate what to do with a crash's leftovers.

`scripts/set-aside.py` decides what is safe to set aside (tests/pack/test_set_aside.py). The prompts decide
when it runs and what each answer means, and the lane contract defines the words both use. These tests keep
the prose and the script in agreement, so a renamed flag, exit code or ledger entry fails here instead of
leaving a lane that stops, or one that carries on over unsaved work.

Acceptance criteria
- Given the commands the prompts show, when their flags are read, then the script accepts every one.
- Given the script's exit codes, when Assemble reads its output, then the prompt says what to do with each.
- Given the lane contract, when a lane crashes, then it defines how allowed paths match, which cases stop
  and ask, that a crash branch is never merged or deleted, and that an unpushed one is reported as local only.
- Given a project with no gate, when a crash is set aside, then the docs say every crash stops and asks.
"""

from __future__ import annotations

import importlib.util
import re
import shlex

from aididit._pack import PACK_DIR

ASSEMBLE = "stages/assemble/speckit.aididit.assemble.md"
ITERATE = "stages/iterate/speckit.aididit.iterate.md"
CONTRACT = "shared/lane-contract.md"
GUIDE = PACK_DIR.parents[2] / "docs" / "board-and-lanes.md"
COMMAND = re.compile(r"python \.specify/extensions/aididit/scripts/set-aside\.py ([^\n`]+)")
LOCAL_ONLY = "local only, not yet saved off the box"


def _text(rel: str) -> str:
    return (PACK_DIR / rel).read_text(encoding="utf-8")


def _script():
    spec = importlib.util.spec_from_file_location(
        "aididit.pack.scripts.set_aside", PACK_DIR / "scripts/set-aside.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    level = heading.split(" ", 1)[0]
    following = re.search(rf"^{level} ", text[start + len(heading) :], re.M)
    return text[start : start + len(heading) + following.start()] if following else text[start:]


def _documented_commands(text: str) -> list[list[str]]:
    return [shlex.split(re.sub(r"<[^>]+>", "x", match)) for match in COMMAND.findall(text)]


def test_every_command_the_prompts_show_uses_flags_the_script_accepts():
    parser = _script()._parser()
    commands = _documented_commands(_text(ASSEMBLE)) + _documented_commands(_text(ITERATE))

    assert len(commands) >= 2, "Assemble and Iterate each show how to call the script"
    for argv in commands:
        parser.parse_args(argv)


def test_assemble_runs_the_script_for_every_resume_line_before_it_relaunches_the_link():
    phase0 = _section(_text(ASSEMBLE), "## Phase 0: Preflight")
    set_aside = phase0.index("set its leftovers aside")

    assert phase0.index("`RESUME <lane>") < set_aside < phase0.index("Write each link's `SPAWNED` entry")
    assert "--board <board.markdown_path>" in phase0
    assert "A `NEXT` line needs no set-aside" in phase0


def test_assemble_says_what_to_do_with_every_answer_the_script_gives():
    phase0 = _section(_text(ASSEMBLE), "## Phase 0: Preflight")
    script = _script()

    for row in (
        "| `CLEAN` (0)",
        "| `SETASIDE branch=... pushed=yes` (0)",
        "| `SETASIDE branch=... pushed=pending` (0)",
    ):
        assert row in phase0
    assert "| `STOP <reason>` (3)" in phase0 and "| `SETASIDE branch=... pushed=no` (4)" in phase0
    for code in (0, 3, 4):
        assert code in script.EXIT_MEANINGS
    assert "reason=leftovers`" in phase0 and "reason=leftovers-not-saved`" in phase0
    assert re.search(r"\| `STOP <reason>` \(3\) \| Do not relaunch\.", phase0)
    assert re.search(r"\| `SETASIDE branch=\.\.\. pushed=no` \(4\) \| Do not relaunch\.", phase0)
    assert "push.allow_ungated: true" in phase0


def test_the_report_and_the_resume_file_name_what_was_set_aside_and_say_when_it_is_local_only():
    text = _text(ASSEMBLE)
    report = _section(text, "## Phase 4: Aggregate report")

    assert "| Set aside |" in report and "set-aside.py --report" in report
    assert LOCAL_ONLY in report
    assert "what was set aside" in text and LOCAL_ONLY in text


def test_iterate_retries_pending_crash_branches_after_each_per_task_push_and_never_recovers_from_one():
    text = _text(ITERATE)
    pushing = _section(text, "### Pushing after each task")
    step0 = _section(text, "## Step 0 — Prerequisites and Context")

    assert "--push-pending" in pushing and "`BLOCKED <branch>`" in pushing and "`MISSING <branch>`" in pushing
    assert "Stop and ask the human" in pushing
    assert "`SETASIDE` entry" in step0 and "Do not recover from that branch" in step0


def test_the_contract_defines_how_allowed_paths_are_written_and_matched():
    section = _section(_text(CONTRACT), "### Allowed paths: how they are written and matched")

    for phrase in ("commas or whitespace", "case-sensitive", "`**`", "`*`", "`?`", "trailing `/`", "no `..`"):
        assert phrase in section, phrase
    assert "no allowed areas, so every path is outside" in section
    assert "handoff note's line first" in section and "kickoff" in section


def test_the_contract_lists_every_case_that_stops_and_asks_and_the_branch_rules():
    section = _section(_text(CONTRACT), "### Crash leftovers")

    for case in (
        "no crash on record",
        "cut off twice or still running",
        "outside the allowed areas",
        "symlink",
        "submodule",
        "nested repository",
        "merge, rebase, cherry-pick, revert or bisect",
        "`index.lock`",
        "not the branch named in the handoff note",
        "crash branch name that already exists",
    ):
        assert case in section, case
    assert "crash/<lane-id>/<utc>" in section
    assert "no lane, stage or script merges or deletes one" in section
    assert LOCAL_ONLY in section
    assert "pushed only through `push-branch.py`" in section
    assert "No `git clean`, `git reset`, `git stash` or checkout" in section


def test_the_contract_defines_the_two_new_ledger_entries_and_says_the_scan_ignores_them():
    entries = _section(_text(CONTRACT), "### Entry lines")

    assert "`SETASIDE link=<link> lane=<lane-id> branch=crash/<lane-id>/<utc> sha=<sha>" in entries
    assert "`SETASIDESTOP link=<link> reason=<word>`" in entries
    assert "The resume scan ignores both." in entries


def test_the_guide_says_a_project_with_no_gate_stops_on_every_crash_and_gives_the_ci_guidance():
    section = _section(GUIDE.read_text(encoding="utf-8"), "## 🩹 A Crash Mid-Task")

    assert "no `push.gates` gets a stop\nand ask on every crash" in section
    assert "With no gate configured the push is refused too" in section
    assert "branches-ignore: ['crash/**']" in section and "`on:` block" in section
    assert "never merges or deletes" in section
    assert "https://" not in section and "http://" not in section and "github.com" not in section
