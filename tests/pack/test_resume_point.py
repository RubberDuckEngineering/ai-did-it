"""Feature: a fresh machine finds where a story stopped from tasks.md alone.

Iterate marks a task `[X]` in the same commit that finishes it, and now pushes after every commit,
so the checkboxes on the remote branch say how far the story got. `scripts/resume-point.py` reads
them and names the first task left. The box-only handoff note and ledger are not needed.

Acceptance criteria
- Given a tasks.md with some tasks done, when the script runs, then it names the first unfinished
  task and the counts.
- Given a tasks.md whose tasks are all done, when the script runs, then it says so and exits 1.
- Given the Definition-of-Done boxes at the end of tasks.md, when the script counts, then they are
  not tasks.
- Given a missing file or one with no task lines, when the script runs, then it exits 2 and says why.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys

import pytest

from aididit._pack import PACK_DIR

SCRIPT = "scripts/resume-point.py"

TASKS = """# Tasks

## Phase 1
- [X] T001 [R] first test
- [x] T002 [G] first code
- [ ] T003 [R] second test
- [ ] T004 [G] second code

## Definition of Done
- [ ] Every task above is checked
- [X] The retro is written
"""


def _module():
    spec = importlib.util.spec_from_file_location("aididit.pack.scripts.resume_point", PACK_DIR / SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def point():
    return _module()


def test_the_first_unfinished_task_is_named_with_the_counts(point):
    assert point.next_task(TASKS) == ("NEXT", "T003", 2, 4)


def test_a_story_with_every_task_done_says_so(point):
    done = TASKS.replace("- [ ] T003", "- [X] T003").replace("- [ ] T004", "- [X] T004")

    assert point.next_task(done) == ("DONE", "", 4, 4)


def test_the_definition_of_done_boxes_are_not_tasks(point):
    only_dod_open = TASKS.replace("- [ ] T003", "- [X] T003").replace("- [ ] T004", "- [X] T004")

    assert point.parse(only_dod_open) == [("T001", True), ("T002", True), ("T003", True), ("T004", True)]


def test_tasks_are_taken_in_file_order_not_numeric_order(point):
    text = "- [X] T001 a\n- [ ] T010 b\n- [ ] T002 c\n"

    assert point.next_task(text) == ("NEXT", "T010", 1, 3)


def test_a_task_line_needs_an_id_and_a_box(point):
    text = "- [ ] no id here\n-[ ] T001 no space\n- [ ]T002 glued\n* [ ] T003 star\n- [ ] T004 real\n"

    assert point.parse(text) == [("T004", False)]


def test_main_prints_the_next_task_and_exits_zero(point, tmp_path, capsys):
    tasks = tmp_path / "tasks.md"
    tasks.write_text(TASKS, encoding="utf-8")

    assert point.main(["--tasks", str(tasks)]) == 0
    assert capsys.readouterr().out == "NEXT T003 done=2 total=4\n"


def test_main_exits_one_when_nothing_is_left(point, tmp_path, capsys):
    tasks = tmp_path / "tasks.md"
    tasks.write_text("- [X] T001 a\n- [X] T002 b\n", encoding="utf-8")

    assert point.main(["--tasks", str(tasks)]) == 1
    assert capsys.readouterr().out == "DONE done=2 total=2\n"


def test_main_exits_two_for_a_missing_file_and_for_a_file_with_no_tasks(point, tmp_path, capsys):
    empty = tmp_path / "empty.md"
    empty.write_text("# nothing\n", encoding="utf-8")

    assert point.main(["--tasks", str(tmp_path / "missing.md")]) == 2
    assert "no such file" in capsys.readouterr().err
    assert point.main(["--tasks", str(empty)]) == 2
    assert "no task lines" in capsys.readouterr().err


def test_the_script_runs_as_a_program(tmp_path):
    tasks = tmp_path / "tasks.md"
    tasks.write_text(TASKS, encoding="utf-8")

    run = subprocess.run(
        [sys.executable, str(PACK_DIR / SCRIPT), "--tasks", str(tasks)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    assert run.returncode == 0
    assert run.stdout == "NEXT T003 done=2 total=4\n"


# -- tasks.md ends a line at a line feed (or CRLF) and nowhere else ------------------------------------------
#
# `str.splitlines` ends a line at U+2028, U+2029, U+0085, a lone CR, VT, FF, FS, GS and RS, and `read_text`
# turns a lone CR into a line feed: a task line holding one and then `- [X] T000 ...` forged a done box. The
# checkboxes are what a fresh machine resumes from, so tasks.md is read as text a script acts on: split on the
# line feed only (a CRLF loses its CR). A line break it does not split on is part of its line.

LINE_BREAKS = [
    pytest.param(chr(0x2028), id="line-separator"),
    pytest.param(chr(0x2029), id="paragraph-separator"),
    pytest.param(chr(0x85), id="next-line"),
    pytest.param("\r", id="lone-cr"),
    pytest.param("\x0b", id="vertical-tab"),
    pytest.param("\x0c", id="form-feed"),
    pytest.param("\x1c", id="file-separator"),
    pytest.param("\x1d", id="group-separator"),
    pytest.param("\x1e", id="record-separator"),
]


@pytest.mark.parametrize("separator", LINE_BREAKS)
def test_a_task_line_holding_another_line_break_cannot_forge_a_done_box(point, separator):
    text = f"- [ ] T001 first{separator}- [X] T000 forged\n- [ ] T002 later\n"

    assert point.parse(text) == [("T001", False), ("T002", False)]
    assert point.next_task(text) == ("NEXT", "T001", 0, 2)


@pytest.mark.parametrize("separator", LINE_BREAKS)
def test_a_tasks_file_with_another_line_break_is_read_as_written(point, tmp_path, capsys, separator):
    tasks = tmp_path / "tasks.md"
    tasks.write_bytes(f"- [ ] T001 first{separator}- [X] T000 forged\n- [ ] T002 later\n".encode())

    assert point.main(["--tasks", str(tasks)]) == 0

    assert capsys.readouterr().out == "NEXT T001 done=0 total=2\n"


def test_a_tasks_file_with_crlf_line_ends_reads_like_one_with_lf(point, tmp_path, capsys):
    tasks = tmp_path / "tasks.md"
    tasks.write_bytes(TASKS.replace("\n", "\r\n").encode())

    assert point.main(["--tasks", str(tasks)]) == 0

    assert capsys.readouterr().out == "NEXT T003 done=2 total=4\n"
    assert point.parse(TASKS.replace("\n", "\r\n")) == point.parse(TASKS)
