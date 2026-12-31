"""Feature: a story whose lane crashed mid-task loses nothing and redoes only the cut-off task.

The drill, run with real git, a bare repository as the remote and real processes: a lane works tasks 1 and 2
of 4, then a task-3 process is killed while it is writing files. The scripts then run exactly as Assemble
runs them: `set-aside.py` for the crash, `resume-point.py` for where to restart. Nothing here touches a
hosted service.

Acceptance criteria
- (a) Given a crash mid-task with leftovers inside the allowed areas, when the lane is resumed, then a crash
  branch exists locally and on the remote with exactly those files, the tree is clean, only the cut-off task
  and the ones after it run, and the report names the branch and the task.
- (b) Given a leftover outside the areas, then it stops and asks and nothing moves.
- (c) Given a dirty tree and no crash on record, then it stops, as it always did.
- (d) Given a planted secret in the leftovers, then nothing is pushed and the lane stops.
- (e) Given leftovers inside and outside the areas at once, then it stops and nothing moves.
- (f) Given a symlink among the leftovers, then it stops and nothing moves.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from aididit._pack import PACK_DIR

ASIDE = str(PACK_DIR / "scripts/set-aside.py")
PUSH = str(PACK_DIR / "scripts/push-branch.py")
POINT = str(PACK_DIR / "scripts/resume-point.py")
LANE = "l3-drill"
BRANCH = "item-9-drill"
TASKS = "specs/001-drill/tasks.md"
TOKEN = "AK" + "IA" + "Q" * 16
SCANNER = (
    "import pathlib, re, sys\n"
    "hits = [p for p in pathlib.Path('.').rglob('*') if p.is_file() and '.git' not in p.parts\n"
    "        and re.search('AK' + 'IA[0-9A-Z]{16}', p.read_text(errors='ignore'))]\n"
    "sys.exit(1 if hits else 0)\n"
)
ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
    "GIT_TERMINAL_PROMPT": "0",
}


def git(cwd, *args):
    done = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", env=ENV, check=False
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def program(*argv):
    return subprocess.run(
        [sys.executable, *argv], capture_output=True, text=True, encoding="utf-8", env=ENV, check=False
    )


class Drill:
    def __init__(self, base, gate=("pass",)):
        self.base = base
        self.remote = base / "remote.git"
        self.work = base / "work"
        self.lane_dir = base / "lanes" / LANE
        self.ledger = self.lane_dir / "ledger.md"
        self.config = base / "config.yml"
        self.config.write_text(
            "push:\n  gates: " + json.dumps([[sys.executable, "-c", gate[0]]]) + "\n  allow_ungated: false\n"
        )
        git(base, "init", "-q", "--bare", "-b", "main", str(self.remote))
        self.work.mkdir()
        git(self.work, "init", "-q", "-b", "main")
        git(self.work, "remote", "add", "origin", str(self.remote))
        (self.work / ".gitignore").write_text("*.log\n", encoding="utf-8")
        (self.work / "README.md").write_text("project\n", encoding="utf-8")
        git(self.work, "add", ".gitignore", "README.md")
        git(self.work, "commit", "-q", "-m", "chore: start")
        git(self.work, "push", "-q", "origin", "main")
        git(self.work, "switch", "-q", "-c", BRANCH)
        (self.work / "specs/001-drill").mkdir(parents=True)
        (self.work / TASKS).write_text(
            "".join(f"- [ ] T00{n} do task {n}\n" for n in range(1, 5)), encoding="utf-8"
        )
        git(self.work, "add", TASKS)
        git(self.work, "commit", "-q", "-m", "docs(spec): draft the drill story")
        self.lane_dir.mkdir(parents=True)
        (self.lane_dir / "handoff.md").write_text(
            f"# Handoff\n- worktree: {self.work}   branch: {BRANCH}\n"
            "- allowed paths: src/**, tests/**, specs/**\n",
            encoding="utf-8",
        )
        self.ledger.write_text("- 2026-12-18T20:00Z START link=iterate\n", encoding="utf-8")
        self.ran = []
        assert self.push().returncode == 0

    def push(self):
        return program(
            PUSH, "--repo", str(self.work), "--ledger", str(self.ledger), "--config", str(self.config)
        )

    def do_task(self, number):
        (self.work / f"src/task{number}.py").parent.mkdir(exist_ok=True)
        (self.work / f"src/task{number}.py").write_text(f"work {number}\n", encoding="utf-8")
        tasks = self.work / TASKS
        tasks.write_text(
            tasks.read_text(encoding="utf-8").replace(f"- [ ] T00{number} ", f"- [X] T00{number} "),
            encoding="utf-8",
        )
        git(self.work, "add", f"src/task{number}.py", TASKS)
        git(self.work, "commit", "-q", "-m", f"feat: task {number}")
        self.ran.append(f"T00{number}")
        assert self.push().returncode == 0

    def crash_mid_task(self, files):
        """A task-3 process writes files and is killed (SIGKILL, or TerminateProcess) before it commits."""
        writer = (
            "import pathlib, sys, time\n"
            "for name in sys.argv[1:]:\n"
            "    p = pathlib.Path(name)\n"
            "    p.parent.mkdir(parents=True, exist_ok=True)\n"
            "    p.write_text('half done\\n')\n"
            "print('written', flush=True)\n"
            "time.sleep(60)\n"
        )
        child = subprocess.Popen(
            [sys.executable, "-c", writer, *files],
            cwd=self.work,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        assert child.stdout.readline().strip() == "written"
        child.kill()
        child.wait()
        assert child.returncode != 0, "the writer was killed, it did not finish"

    def set_aside(self, *extra):
        return program(
            ASIDE, "--lane", LANE, "--repo", str(self.work), "--ledger", str(self.ledger),
            "--config", str(self.config), *extra,
        )  # fmt: skip

    def resume_point(self):
        done = program(POINT, "--tasks", str(self.work / TASKS))
        return done.returncode, done.stdout.strip()

    def status(self):
        return git(self.work, "status", "--porcelain", "--ignored", "--untracked-files=all")

    def dirty(self):
        out = git(self.work, "status", "--porcelain", "--untracked-files=all")
        return [line for line in out.splitlines() if ".specify" not in line]

    def remote_heads(self):
        out = git(self.work, "ls-remote", "--heads", str(self.remote))
        return {line.split("refs/heads/")[1]: line.split()[0] for line in out.splitlines()}

    def crash_branches(self):
        return git(self.work, "branch", "--list", "crash/*", "--format=%(refname:short)").splitlines()


def two_tasks_done(tmp_path, **kwargs):
    drill = Drill(tmp_path, **kwargs)
    drill.do_task(1)
    drill.do_task(2)
    return drill


LEFTOVERS = ["src/feature.py", "tests/test_feature.py", "specs/001-drill/notes.md"]


def test_a_crash_mid_task_costs_only_the_cut_off_task_and_keeps_every_leftover(tmp_path):
    drill = two_tasks_done(tmp_path)
    (drill.work / "scratch.log").write_text("ignored, may hold a secret\n", encoding="utf-8")
    drill.crash_mid_task(LEFTOVERS)
    assert sorted(line[3:] for line in drill.dirty()) == sorted(LEFTOVERS)
    lane_tip = git(drill.work, "rev-parse", BRANCH)

    done = drill.set_aside()

    assert done.returncode == 0, done.stdout + done.stderr
    [branch] = drill.crash_branches()
    assert branch.startswith(f"crash/{LANE}/") and done.stdout.startswith(f"SETASIDE branch={branch} ")
    assert done.stdout.strip().endswith("pushed=yes")
    changed = git(drill.work, "diff", "--name-status", f"{BRANCH}..{branch}").splitlines()
    assert sorted(changed) == sorted(f"A\t{name}" for name in LEFTOVERS)
    assert drill.remote_heads()[branch] == git(drill.work, "rev-parse", branch)
    assert drill.dirty() == [] and (drill.work / "scratch.log").exists()
    assert "scratch.log" not in git(drill.work, "ls-tree", "-r", "--name-only", branch)
    assert (
        git(drill.work, "branch", "--show-current") == BRANCH
        and git(drill.work, "rev-parse", BRANCH) == lane_tip
    )

    assert drill.resume_point() == (0, "NEXT T003 done=2 total=4")
    drill.ran.clear()
    drill.do_task(3)
    drill.do_task(4)
    assert drill.ran == ["T003", "T004"], "only the cut-off task and the ones after it run"
    assert drill.resume_point() == (1, "DONE done=4 total=4")

    report = drill.set_aside("--report")
    assert (
        report.stdout.strip() == f"CRASHBRANCH {branch} sha={git(drill.work, 'rev-parse', branch)} pushed=yes"
    )
    assert (
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", branch, BRANCH], cwd=drill.work, check=False, env=ENV
        ).returncode
        == 1
    ), "a crash branch is never merged"
    assert branch in drill.remote_heads(), "and never deleted"


def test_a_leftover_outside_the_areas_stops_and_asks_and_nothing_moves(tmp_path):
    drill = two_tasks_done(tmp_path)
    drill.crash_mid_task(["src/feature.py", "docs/notes.md"])
    before = drill.status()

    done = drill.set_aside()

    assert done.returncode == 3 and done.stdout.startswith("STOP outside-areas")
    assert "docs/notes.md (outside-areas)" in done.stdout and "src/feature.py" not in done.stdout
    assert drill.status() == before and drill.crash_branches() == []
    assert set(drill.remote_heads()) == {"main", BRANCH}


def test_a_dirty_tree_with_no_crash_on_record_is_the_old_stop(tmp_path):
    drill = two_tasks_done(tmp_path)
    drill.ledger.write_text(
        "- 2026-12-18T20:00Z START link=iterate\n- 2026-12-18T20:30Z FINISH link=iterate outcome=handoff\n",
        encoding="utf-8",
    )
    drill.crash_mid_task(["src/feature.py"])
    before = drill.status()

    done = drill.set_aside()

    assert done.returncode == 3 and done.stdout.startswith("STOP no-crash")
    assert drill.status() == before and drill.crash_branches() == []


def test_a_planted_secret_in_the_leftovers_is_not_pushed_and_the_lane_stops(tmp_path):
    drill = two_tasks_done(tmp_path, gate=(SCANNER,))
    drill.crash_mid_task(["src/feature.py"])
    (drill.work / "src/feature.py").write_text(f"KEY = '{TOKEN}'\n", encoding="utf-8")

    done = drill.set_aside()

    assert done.returncode == 4, done.stdout + done.stderr
    assert "pushed=no" in done.stdout and TOKEN not in done.stdout + done.stderr
    [branch] = drill.crash_branches()
    assert branch not in drill.remote_heads() and set(drill.remote_heads()) == {"main", BRANCH}
    assert drill.dirty() == []
    assert TOKEN in git(drill.work, "show", f"{branch}:src/feature.py"), "kept locally, on the crash branch"
    assert drill.ledger.read_text(encoding="utf-8").splitlines()[-1].split()[2] == "PUSHBLOCKED"
    assert TOKEN not in drill.ledger.read_text(encoding="utf-8")


def test_a_tree_with_leftovers_inside_and_outside_the_areas_moves_nothing(tmp_path):
    drill = two_tasks_done(tmp_path)
    drill.crash_mid_task(["src/feature.py", "tests/test_feature.py", "README.md"])
    before = drill.status()

    done = drill.set_aside()

    assert done.returncode == 3 and "README.md (outside-areas)" in done.stdout
    assert drill.status() == before and drill.crash_branches() == []


def test_a_symlink_among_the_leftovers_moves_nothing(tmp_path):
    drill = two_tasks_done(tmp_path)
    drill.crash_mid_task(["src/feature.py"])
    try:
        os.symlink("../README.md", drill.work / "src/readme-link")
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create symlinks here")
    before = drill.status()

    done = drill.set_aside()

    assert done.returncode == 3 and "src/readme-link (symlink)" in done.stdout
    assert drill.status() == before and drill.crash_branches() == []
