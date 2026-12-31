"""Feature: a story that loses its machine mid-way redoes at most one task.

The drill, run with real git and a bare repository standing in for the remote: a story of four tasks
is worked on one machine; the machine is lost after task 2; a fresh machine clones the remote, finds
the branch, reads the checkboxes and carries on. Only the tasks after the last pushed one run again.
Nothing here touches a hosted service.

Acceptance criteria
- Given the machine is lost after task 2 of 4, when a fresh clone resumes, then only task 3 onward runs.
- Given task 3 was committed but could not be pushed before the machine was lost, when a fresh clone
  resumes, then it redoes task 3 and no other task.
- Given Draft's artifacts were committed before the first task, when the machine is lost before task 1
  is done, then the fresh clone still has them because Iterate pushed at its start.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import stat
import subprocess
import sys

from aididit._pack import PACK_DIR

PUSH = str(PACK_DIR / "scripts/push-branch.py")
POINT = str(PACK_DIR / "scripts/resume-point.py")
ITEM = "item-7"
BRANCH = f"{ITEM}-demo"
TASKS_FILE = "specs/001-demo/tasks.md"
GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
    "GIT_TERMINAL_PROMPT": "0",
}


def git(cwd, *args):
    run = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", env=GIT_ENV, check=False
    )
    assert run.returncode == 0, run.stderr
    return run.stdout.strip()


def wipe(path):
    def make_writable(function, target, *_):
        # Git can still be running its own background maintenance in the folder: a file it removes
        # between the scan and the delete is already gone, which is what we wanted.
        if not os.path.lexists(target):
            return
        os.chmod(target, stat.S_IWRITE)
        with contextlib.suppress(FileNotFoundError):
            function(target)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=make_writable)
    else:
        shutil.rmtree(path, onerror=make_writable)


class Machine:
    """One machine: a clone, the project's push settings and a lane ledger kept outside the clone."""

    def __init__(self, base, remote):
        self.base, self.remote, self.work = base, remote, base / "work"
        base.mkdir(parents=True)
        self.work.mkdir()
        self.config = base / "config.yml"
        self.ledger = base / "lanes" / "ledger.md"
        self.config.write_text(
            "push:\n  gates: " + json.dumps([[sys.executable, "-c", "pass"]]) + "\n  allow_ungated: false\n"
        )
        self.ran = []

    def push(self, strict=False):
        argv = [
            sys.executable,
            PUSH,
            "--repo",
            str(self.work),
            "--ledger",
            str(self.ledger),
            "--config",
            str(self.config),
        ]
        return subprocess.run(
            [*argv, *(["--strict"] if strict else [])],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def do_task(self, number):
        """One task, the way Iterate does it: the work, the box ticked, one commit, then a push."""
        (self.work / f"task{number}.txt").write_text(f"work for task {number}\n", encoding="utf-8")
        tasks = self.work / TASKS_FILE
        tasks.write_text(
            tasks.read_text(encoding="utf-8").replace(f"- [ ] T00{number} ", f"- [X] T00{number} "),
            encoding="utf-8",
        )
        git(self.work, "add", f"task{number}.txt", TASKS_FILE)
        git(self.work, "commit", "-q", "-m", f"feat: task {number}")
        self.ran.append(f"T00{number}")
        return self.push()

    def resume_point(self):
        run = subprocess.run(
            [sys.executable, POINT, "--tasks", str(self.work / TASKS_FILE)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        return run.returncode, run.stdout.strip()


def start_story(tmp_path):
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    first = Machine(tmp_path / "box1", remote)
    git(first.work, "init", "-q", "-b", "main")
    git(first.work, "remote", "add", "origin", str(remote))
    (first.work / "README.md").write_text("project\n", encoding="utf-8")
    git(first.work, "add", "README.md")
    git(first.work, "commit", "-q", "-m", "chore: start")
    git(first.work, "push", "-q", "origin", "main")
    git(first.work, "switch", "-q", "-c", BRANCH)
    # Draft's artifacts, committed on the lane branch and not yet pushed.
    (first.work / "specs/001-demo").mkdir(parents=True)
    (first.work / TASKS_FILE).write_text(
        "# Tasks\n"
        + "".join(f"- [ ] T00{n} do task {n}\n" for n in range(1, 5))
        + "\n- [ ] Definition of done\n",
        encoding="utf-8",
    )
    git(first.work, "add", TASKS_FILE)
    git(first.work, "commit", "-q", "-m", "docs(spec): draft the demo story")
    return first


def fresh_machine(tmp_path, remote, name="box2"):
    """A new machine finds the story the way Iterate's Step 0 does: ls-remote, clone, check out."""
    machine = Machine(tmp_path / name, remote)
    machine.work.rmdir()
    git(machine.base, "clone", "-q", str(remote), str(machine.work))
    heads = git(machine.work, "ls-remote", "--heads", "origin", f"{ITEM}-*")
    found = [line.split("refs/heads/")[1] for line in heads.splitlines()]
    assert found == [BRANCH]
    git(machine.work, "switch", "-q", "-c", found[0], "--track", f"origin/{found[0]}")
    return machine


def test_a_machine_lost_after_task_2_costs_nothing_already_pushed(tmp_path):
    box = start_story(tmp_path)
    assert box.push().returncode == 0, "push at Iterate's start"
    for number in (1, 2):
        assert box.do_task(number).returncode == 0
    remote = box.remote
    wipe(box.base)

    fresh = fresh_machine(tmp_path, remote)

    assert fresh.resume_point() == (0, "NEXT T003 done=2 total=4")
    assert (fresh.work / "task1.txt").exists() and (fresh.work / "task2.txt").exists()
    for number in (3, 4):
        assert fresh.do_task(number).returncode == 0
    assert fresh.ran == ["T003", "T004"]
    assert fresh.resume_point() == (1, "DONE done=4 total=4")
    assert git(fresh.work, "rev-list", "--count", f"origin/main..origin/{BRANCH}") == "5"


def test_a_task_committed_but_not_pushed_when_the_machine_is_lost_is_the_only_one_redone(tmp_path):
    box = start_story(tmp_path)
    assert box.push().returncode == 0
    for number in (1, 2):
        assert box.do_task(number).returncode == 0
    good_remote = str(box.remote)
    git(box.work, "remote", "set-url", "origin", str(tmp_path / "unplugged.git"))
    failed = box.do_task(3)
    assert failed.returncode == 0, "an unreachable remote is recorded and the lane keeps working"
    assert "PUSHFAIL" in box.ledger.read_text(encoding="utf-8")
    wipe(box.base)

    fresh = fresh_machine(tmp_path, good_remote)

    assert fresh.resume_point() == (0, "NEXT T003 done=2 total=4")
    for number in (3, 4):
        assert fresh.do_task(number).returncode == 0
    assert fresh.ran == ["T003", "T004"]


def test_the_push_at_iterates_start_saves_drafts_artifacts_before_task_1(tmp_path):
    box = start_story(tmp_path)
    assert box.push().returncode == 0
    remote = box.remote
    wipe(box.base)

    fresh = fresh_machine(tmp_path, remote)

    assert fresh.resume_point() == (0, "NEXT T001 done=0 total=4")
    assert (fresh.work / TASKS_FILE).exists()


def test_without_the_start_push_a_lost_machine_loses_draft(tmp_path):
    box = start_story(tmp_path)
    remote = box.remote
    wipe(box.base)
    fresh = Machine(tmp_path / "box2", remote)
    fresh.work.rmdir()
    git(fresh.base, "clone", "-q", str(remote), str(fresh.work))

    heads = git(fresh.work, "ls-remote", "--heads", "origin", f"{ITEM}-*")

    assert heads == ""
