"""Feature: a lane rebuilt from a remote branch starts its next link, and nothing else about the scan changes.

When a box is lost its lane ledgers go with it. `scripts/rebuild-lanes.py` writes a `REBUILT` entry for a lane
it recreates from a remote branch: "this lane's work up to `link` is on the branch, and `link` has not begun
on this box". The scan reads it as exactly that, without inventing a FINISH or a START. The first group of
tests pins what the scan did before the new kind existed, so that none of it moves.

Acceptance criteria
- Given every ledger shape the scan handled before, when it runs, then it prints what it always printed.
- Given a ledger that holds only a `REBUILT` entry, when the scan runs, then it prints `NEXT <lane> <link>`.
- Given a rebuilt lane whose link was then started, cut off, finished or asked about, when the scan runs,
  then the `REBUILT` entry counts as no attempt and the lane follows the usual rules from there.
- Given a `REBUILT` entry for a link that is not in the chain, or a line of any other unknown kind, when the
  scan runs, then it is not an entry.
"""

from __future__ import annotations

import importlib.util

import pytest

from aididit._pack import PACK_DIR

SCAN = "scripts/resume-scan.py"


@pytest.fixture(scope="module")
def scan():
    spec = importlib.util.spec_from_file_location("aididit.pack.scripts.resume_scan", PACK_DIR / SCAN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _lane(lanes, name, *entries):
    folder = lanes / name
    folder.mkdir(parents=True)
    body = "\n".join(f"- 2026-12-18T10:{n:02d}Z {entry}" for n, entry in enumerate(entries))
    (folder / "ledger.md").write_text(f"# Ledger: lane {name}\n\n{body}\n", encoding="utf-8")


def _run(scan, tmp_path, *entries, alive=()):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", *entries)
    running = {str(pid) for pid in alive}
    return scan.scan(lanes, is_alive=lambda pid, boot: pid in running)


PINNED = [
    ([], []),
    (["START link=ideate"], ["RESUME l1-a ideate cut-off=1"]),
    (["START link=draft", "FINISH link=draft outcome=handoff"], ["NEXT l1-a iterate"]),
    (["FINISH link=draft outcome=handoff"], ["NEXT l1-a iterate"]),
    (
        [
            "FINISH link=draft outcome=handoff",
            "SPAWNED lane=l1-a link=iterate pid=inline",
            "START link=iterate",
        ],
        ["RESUME l1-a iterate cut-off=1"],
    ),
    (["START link=iterate", "START link=iterate"], ["ASK l1-a iterate cut-off=2"]),
    (
        ["START link=iterate", "SPAWNED lane=l1-a link=iterate pid=inline", "START link=iterate"],
        ["ASK l1-a iterate cut-off=2"],
    ),
    (["START link=iterate", "ASKED link=iterate reason=cut-off-twice"], ["HELD l1-a iterate"]),
    (["START link=iterate", "FINISH link=iterate outcome=handoff"], ["NEXT l1-a deliver"]),
    (["FINISH link=deliver outcome=awaiting-merge"], ["AWAIT-MERGE l1-a deliver"]),
    (["FINISH link=tidy outcome=complete"], []),
    (["FINISH link=ideate outcome=declined"], []),
    (["REPORT: free text", "DECISION D-1: x", "START link=review"], []),
]


@pytest.mark.parametrize("entries, expected", PINNED)
def test_the_scan_prints_what_it_always_printed_for_every_older_ledger_shape(
    scan, tmp_path, entries, expected
):
    assert _run(scan, tmp_path, *entries) == expected


def test_a_pid_that_is_alive_is_still_running_not_cut_off(scan, tmp_path):
    entries = ["SPAWNED lane=l1-a link=iterate pid=77 boot=b1", "START link=iterate"]

    assert _run(scan, tmp_path, *entries, alive=(77,)) == ["RUNNING l1-a iterate"]


def test_a_ledger_that_holds_only_a_rebuilt_entry_starts_its_link(scan, tmp_path):
    assert _run(scan, tmp_path, "REBUILT link=iterate branch=AID-4-x sha=abc1234") == ["NEXT l1-a iterate"]


def test_rebuilt_notes_with_other_fields_are_read_by_their_link_alone(scan, tmp_path):
    entries = ["REBUILT link=iterate lane=l1-a branch=b item=AID-4 sha=abc next=T003 done=2 total=4"]

    assert _run(scan, tmp_path, *entries) == ["NEXT l1-a iterate"]


def test_a_rebuilt_entry_is_no_attempt_so_one_cut_off_is_still_a_resume(scan, tmp_path):
    entries = ["REBUILT link=iterate", "SPAWNED lane=l1-a link=iterate pid=inline", "START link=iterate"]

    assert _run(scan, tmp_path, *entries) == ["RESUME l1-a iterate cut-off=1"]


def test_a_rebuilt_lane_cut_off_twice_asks_like_any_other(scan, tmp_path):
    entries = [
        "REBUILT link=iterate",
        "SPAWNED lane=l1-a link=iterate pid=inline",
        "START link=iterate",
        "START link=iterate",
    ]

    assert _run(scan, tmp_path, *entries) == ["ASK l1-a iterate cut-off=2"]


def test_a_rebuilt_lane_that_started_and_finished_moves_on_to_the_next_link(scan, tmp_path):
    entries = [
        "REBUILT link=iterate",
        "SPAWNED lane=l1-a link=iterate pid=inline",
        "START link=iterate",
        "FINISH link=iterate outcome=handoff",
    ]

    assert _run(scan, tmp_path, *entries) == ["NEXT l1-a deliver"]


def test_a_rebuilt_lane_that_was_asked_about_is_held(scan, tmp_path):
    entries = ["REBUILT link=iterate", "ASKED link=iterate reason=leftovers"]

    assert _run(scan, tmp_path, *entries) == ["HELD l1-a iterate"]


def test_a_rebuilt_lane_whose_process_is_alive_is_running(scan, tmp_path):
    entries = ["REBUILT link=iterate", "SPAWNED lane=l1-a link=iterate pid=77 boot=b1", "START link=iterate"]

    assert _run(scan, tmp_path, *entries, alive=(77,)) == ["RUNNING l1-a iterate"]


def test_the_starting_link_follows_the_newest_rebuilt_entry(scan, tmp_path):
    entries = ["REBUILT link=iterate", "REBUILT link=deliver"]

    assert _run(scan, tmp_path, *entries) == ["NEXT l1-a deliver"]


def test_a_rebuilt_entry_for_a_link_outside_the_chain_is_not_an_entry(scan, tmp_path):
    assert _run(scan, tmp_path, "REBUILT link=review", "REBUILT without a link") == []


def test_the_rebuilt_kind_is_one_the_scan_reads_and_no_action_is_new(scan):
    assert "REBUILT" in scan.KINDS
    assert scan.ACTIONS == ("RESUME", "NEXT", "ASK", "HELD", "RUNNING", "AWAIT-MERGE")
