"""Feature: lanes resume on their own after the orchestrator restarts.

A reboot or a crash leaves lanes half-done, and nothing notices until a person does. Assemble now
begins every run by reading each lane's ledger with the shipped `scripts/resume-scan.py`, which
prints one action per lane that needs attention. The prose in the pack says what to do with each
action; this file proves the scan itself.

Acceptance criteria
- Given a link that started and never finished, when the scan runs, then it says to resume that link.
- Given a link that finished and whose next link never began, when the scan runs, then it says to
  start the next link, and it stops saying so once that link has been launched.
- Given several lanes to restart, when the scan numbers them, then no batch is larger than the
  configured batch size, and that size never exceeds the lane cap.
- Given a link cut off twice in a row, when the scan runs, then it says to ask instead of retrying.
- Given a box that was not interrupted, when the scan runs, then it prints nothing and exits 0.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys

import pytest

from aididit._pack import PACK_DIR

SCAN = "scripts/resume-scan.py"
DEAD = 4_000_000  # above Linux's default pid_max (4194304 allows it, but nothing here starts that high)


def _module():
    spec = importlib.util.spec_from_file_location("aididit.pack.scripts.resume_scan", PACK_DIR / SCAN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def scan():
    return _module()


def _lane(lanes, name, *entries, prompt=False):
    folder = lanes / name
    folder.mkdir(parents=True)
    body = "\n".join(f"- 2026-12-18T10:{n:02d}Z {entry}" for n, entry in enumerate(entries))
    (folder / "ledger.md").write_text(f"# Ledger: lane {name}\n\n{body}\n", encoding="utf-8")
    if prompt:
        (folder / "ideate.prompt.md").write_text("prompt\n", encoding="utf-8")
    return folder


def _run(scan, lanes, alive=(), **kwargs):
    running = {str(pid) for pid in alive}
    return scan.scan(lanes, is_alive=lambda pid: pid in running, **kwargs)


def test_an_untouched_box_has_nothing_to_resume(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(
        lanes,
        "l1-a",
        "SPAWNED lane=l1-a link=ideate pid=100",
        "START link=ideate",
        "FINISH link=ideate outcome=handoff",
        "SPAWNED lane=l1-a link=draft pid=101",
        "START link=draft",
        "FINISH link=draft outcome=handoff",
        "FINISH link=tidy outcome=complete",
    )

    assert _run(scan, lanes) == []
    assert scan.scan(tmp_path / "no-such-folder", is_alive=lambda pid: False) == []


def test_a_link_that_started_and_never_finished_is_resumed(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", "SPAWNED lane=l1-a link=draft pid=100", "START link=draft")

    assert _run(scan, lanes) == ["RESUME l1-a draft cut-off=1"]


def test_a_start_with_no_spawn_entry_is_also_a_cut_off_link(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", "FINISH link=ideate outcome=handoff", "START link=draft")

    assert _run(scan, lanes) == ["RESUME l1-a draft cut-off=1"]


def test_a_link_whose_process_is_still_alive_is_left_alone(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", "SPAWNED lane=l1-a link=draft pid=100", "START link=draft")

    assert _run(scan, lanes, alive={100}) == ["RUNNING l1-a draft"]


def test_an_inline_spawn_has_no_process_to_find_so_it_counts_as_cut_off(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", "SPAWNED lane=l1-a link=iterate pid=inline")

    assert _run(scan, lanes, alive={0}) == ["RESUME l1-a iterate cut-off=1"]


def test_a_finished_link_whose_next_link_never_began_starts_it(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", "START link=draft", "FINISH link=draft outcome=handoff")

    assert _run(scan, lanes) == ["NEXT l1-a iterate"]


def test_the_next_link_is_started_exactly_once(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(
        lanes,
        "l1-launched",
        "FINISH link=draft outcome=handoff",
        "SPAWNED lane=l1-launched link=iterate pid=200",
    )
    _lane(lanes, "l1-started", "FINISH link=draft outcome=handoff", "START link=iterate")

    assert _run(scan, lanes, alive={200}) == [
        "RUNNING l1-launched iterate",
        "RESUME l1-started iterate cut-off=1",
    ]


def test_a_link_cut_off_twice_in_a_row_is_asked_about_not_retried(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(
        lanes,
        "l1-a",
        "SPAWNED lane=l1-a link=draft pid=100",
        "START link=draft",
        "SPAWNED lane=l1-a link=draft pid=101",
    )
    _lane(lanes, "l1-b", "SPAWNED lane=l1-b link=draft pid=102", "SPAWNED lane=l1-b link=draft pid=103")

    assert _run(scan, lanes) == ["ASK l1-a draft cut-off=2", "ASK l1-b draft cut-off=2"]


def test_an_earlier_link_that_finished_does_not_count_against_the_next(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(
        lanes,
        "l1-a",
        "SPAWNED lane=l1-a link=ideate pid=100",
        "START link=ideate",
        "SPAWNED lane=l1-a link=ideate pid=101",
        "FINISH link=ideate outcome=handoff",
        "SPAWNED lane=l1-a link=draft pid=102",
    )

    assert _run(scan, lanes) == ["RESUME l1-a draft cut-off=1"]


def test_a_lane_that_was_asked_about_is_held_until_a_person_restarts_it(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(
        lanes,
        "l1-held",
        "SPAWNED lane=l1-held link=draft pid=1",
        "SPAWNED lane=l1-held link=draft pid=2",
        "ASKED link=draft reason=cut-off twice",
    )
    _lane(
        lanes,
        "l1-cleared",
        "SPAWNED lane=l1-cleared link=draft pid=1",
        "SPAWNED lane=l1-cleared link=draft pid=2",
        "ASKED link=draft reason=cut-off twice",
        "SPAWNED lane=l1-cleared link=draft pid=3",
    )

    assert _run(scan, lanes) == ["RESUME l1-cleared draft cut-off=1", "HELD l1-held draft"]


@pytest.mark.parametrize(
    "last",
    [
        "FINISH link=ideate outcome=declined",
        "FINISH link=ideate outcome=discharged",
        "FINISH link=tidy outcome=complete",
    ],
)
def test_a_lane_that_ended_needs_nothing(scan, tmp_path, last):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", "START link=ideate", last)

    assert _run(scan, lanes) == []


def test_a_delivered_lane_waits_for_the_merge_before_investigate(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-wait", "FINISH link=deliver outcome=awaiting-merge")
    _lane(lanes, "l1-merged", "FINISH link=deliver outcome=merged")

    assert _run(scan, lanes) == ["NEXT l1-merged investigate", "AWAIT-MERGE l1-wait deliver"]


def test_a_lane_claimed_but_never_launched_starts_at_ideate(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-claimed", "ASSEMBLE: lane claimed item AID-1", prompt=True)
    _lane(lanes, "l1-nothing", "ASSEMBLE: lane claimed item AID-2")

    assert _run(scan, lanes) == ["NEXT l1-claimed ideate"]


def test_free_text_unknown_kinds_and_unknown_links_are_ignored(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(
        lanes,
        "l1-a",
        "DECISION D-001: scope = one item",
        "START link=review",
        "START without a link",
        "FINISH link=tidy outcome=complete",
        "REPORT: tidy done",
    )
    (lanes / "stray.md").write_text("not a lane\n", encoding="utf-8")
    (lanes / "l1-empty").mkdir()

    assert _run(scan, lanes) == []


def test_batches_are_never_larger_than_the_batch_size(scan, tmp_path):
    lanes = tmp_path / "lanes"
    for n in range(1, 6):
        _lane(lanes, f"l{n}-a", f"SPAWNED lane=l{n}-a link=draft pid={n}")

    lines = _run(scan, lanes, batch_size=2, max_parallel=3)

    assert [line.rsplit(" ", 1)[1] for line in lines] == [
        "batch=1",
        "batch=1",
        "batch=2",
        "batch=2",
        "batch=3",
    ]


def test_a_batch_size_without_a_lane_cap_is_used_as_given(scan, tmp_path, capsys):
    lanes = tmp_path / "lanes"
    for n in range(1, 4):
        _lane(lanes, f"l{n}-a", f"SPAWNED lane=l{n}-a link=draft pid={n}")

    assert scan.main(["--lanes-dir", str(lanes), "--batch-size", "2"], is_alive=lambda p: False) == 1
    assert [line.rsplit(" ", 1)[1] for line in capsys.readouterr().out.splitlines()] == [
        "batch=1",
        "batch=1",
        "batch=2",
    ]


def test_entries_for_another_link_do_not_count_as_attempts_at_this_one(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", "SPAWNED lane=l1-a link=ideate pid=1", "SPAWNED lane=l1-a link=draft pid=2")

    assert _run(scan, lanes) == ["RESUME l1-a draft cut-off=1"]


def test_the_batch_size_never_exceeds_the_lane_cap_and_is_at_least_one(scan, tmp_path):
    lanes = tmp_path / "lanes"
    for n in range(1, 6):
        _lane(lanes, f"l{n}-a", f"SPAWNED lane=l{n}-a link=draft pid={n}")

    capped = _run(scan, lanes, batch_size=9, max_parallel=3)
    floored = _run(scan, lanes, batch_size=0, max_parallel=3)

    assert [line.rsplit(" ", 1)[1] for line in capped] == [
        "batch=1",
        "batch=1",
        "batch=1",
        "batch=2",
        "batch=2",
    ]
    assert [line.rsplit(" ", 1)[1] for line in floored] == [f"batch={n}" for n in range(1, 6)]


def test_asked_held_and_waiting_lanes_take_no_batch_slot(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", "SPAWNED lane=l1-a link=draft pid=1", "SPAWNED lane=l1-a link=draft pid=2")
    _lane(lanes, "l2-b", "SPAWNED lane=l2-b link=draft pid=3")
    _lane(lanes, "l3-c", "FINISH link=deliver outcome=awaiting-merge")

    assert _run(scan, lanes, batch_size=1, max_parallel=1) == [
        "ASK l1-a draft cut-off=2",
        "RESUME l2-b draft cut-off=1 batch=1",
        "AWAIT-MERGE l3-c deliver",
    ]


def test_main_exits_one_when_something_needs_starting_and_zero_otherwise(scan, tmp_path, capsys):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", "SPAWNED lane=l1-a link=draft pid=100")
    _lane(lanes, "l2-b", "FINISH link=tidy outcome=complete")

    code = scan.main(
        ["--lanes-dir", str(lanes), "--batch-size", "2", "--max-parallel", "3"], is_alive=lambda p: False
    )

    assert code == 1
    assert capsys.readouterr().out == "RESUME l1-a draft cut-off=1 batch=1\n"

    quiet = tmp_path / "quiet"
    _lane(quiet, "l1-a", "FINISH link=tidy outcome=complete")
    assert scan.main(["--lanes-dir", str(quiet)], is_alive=lambda p: False) == 0
    assert capsys.readouterr().out == ""


def test_main_treats_held_and_running_and_waiting_lanes_as_nothing_to_start(scan, tmp_path):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", "SPAWNED lane=l1-a link=draft pid=100")
    _lane(lanes, "l2-b", "FINISH link=deliver outcome=awaiting-merge")

    assert scan.main(["--lanes-dir", str(lanes)], is_alive=lambda p: p == "100") == 0


def test_main_defaults_to_the_project_lane_folder(scan, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    _lane(tmp_path / ".specify" / "aididit" / "lanes", "l1-a", "SPAWNED lane=l1-a link=draft pid=1")

    assert scan.main([], is_alive=lambda p: False) == 1
    assert capsys.readouterr().out == "RESUME l1-a draft cut-off=1\n"


def test_the_real_liveness_check_tells_a_running_process_from_a_dead_one(scan):
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()

    assert scan._alive(str(os.getpid())) is True
    assert scan._alive(str(child.pid)) is False
    assert scan._alive("inline") is False


def test_a_process_we_may_not_signal_still_counts_as_alive(scan, monkeypatch):
    def refuse(pid, sig):
        raise PermissionError

    monkeypatch.setattr(os, "kill", refuse)

    assert scan._alive("1") is True


def test_the_script_runs_as_a_program_and_its_exit_code_is_the_check(tmp_path):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", f"SPAWNED lane=l1-a link=draft pid={DEAD}")

    run = subprocess.run(
        [sys.executable, str(PACK_DIR / SCAN), "--lanes-dir", str(lanes)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert run.returncode == 1
    assert run.stdout == "RESUME l1-a draft cut-off=1\n"
