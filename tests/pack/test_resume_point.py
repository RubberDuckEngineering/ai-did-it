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
        check=False,
    )

    assert run.returncode == 0
    assert run.stdout == "NEXT T003 done=2 total=4\n"
