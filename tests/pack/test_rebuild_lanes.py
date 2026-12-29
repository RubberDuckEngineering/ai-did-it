"""Feature: a fresh box finds the stories a lost box left on the remote, and restarts them only when asked.

When a box is lost its lane ledgers, prompt files and handoff notes go with it, so the resume scan prints
nothing on the replacement and every story in flight needs a person to remember it. `scripts/rebuild-lanes.py`
reads the remote's branches (read-only), says what each one is, and, only with `--rebuild`, writes the least
lane state the existing resume path needs. These tests use real git, a bare repository as the remote and a
fresh clone, and a JSON file standing in for the host's pull-request list. Nothing touches a hosted service.

Acceptance criteria
- Given a fresh clone, when the script lists, then every remote branch is placed: a lane to rebuild, a branch
  that has an open or merged PR, a crash branch, a finished branch with no PR, or one it cannot place.
- Given a lane branch and `--rebuild`, when it runs, then the lane's ledger says it was rebuilt, from which
  branch and when, with no invented history, and the resume scan then starts its next link.
- Given a crash branch, an unplaced branch, an unknown PR state or a lane that already exists, when it runs,
  then it is listed and left alone, with `--rebuild` too.
- Given any run, when it finishes, then nothing was pushed, deleted or renamed on the remote, and the only
  files written are under the lanes folder.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import UTC, datetime

import pytest

from aididit._pack import PACK_DIR

SCRIPT = PACK_DIR / "scripts/rebuild-lanes.py"
GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
    "GIT_TERMINAL_PROMPT": "0",
}
NOW = datetime(2026, 12, 18, 21, 0, tzinfo=UTC)


def git(cwd, *args, check=True):
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=GIT_ENV, check=False)
    assert not check or done.returncode == 0, done.stderr
    return done.stdout.strip()


def tasks_text(done, total=4):
    return "# Tasks\n" + "".join(
        f"- [{'X' if n <= done else ' '}] T00{n} task {n}\n" for n in range(1, total + 1)
    )


@pytest.fixture(autouse=True)
def git_identity(monkeypatch):
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(name, GIT_ENV[name])


@pytest.fixture(scope="module")
def rebuild():
    spec = importlib.util.spec_from_file_location("aididit.pack.scripts.rebuild_lanes", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class World:
    """A bare remote that the lost box pushed to, and a fresh clone of it with no lane state."""

    def __init__(self, base):
        self.base = base
        self.remote = base / "remote.git"
        old = base / "old-box"
        git(base, "init", "-q", "--bare", "-b", "main", str(self.remote))
        old.mkdir()
        git(old, "init", "-q", "-b", "main")
        git(old, "remote", "add", "origin", str(self.remote))
        self.write(old, "README.md", "project\n")
        self.write(old, "specs/000-merged/tasks.md", tasks_text(4))
        git(old, "add", "-A")
        git(old, "commit", "-q", "-m", "init")
        git(old, "push", "-q", "origin", "main")
        self.old = old
        self.fresh = base / "fresh"
        self.lanes = self.fresh / ".specify/aididit/lanes"
        self.items = base / "items.tsv"
        self.prs = base / "prs.json"
        self.items.write_text("AID-4\tIn Progress\nAID-9\tIn Review\n", encoding="utf-8")
        self.prs.write_text("[]", encoding="utf-8")

    @staticmethod
    def write(root, name, text):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def branch(self, name, files):
        git(self.old, "switch", "-q", "-c", name, "main")
        for path, text in files.items():
            self.write(self.old, path, text)
        git(self.old, "add", "-A")
        git(self.old, "commit", "-q", "-m", f"work on {name}")
        git(self.old, "push", "-q", "origin", name)
        git(self.old, "switch", "-q", "main")

    def lane_branch(self, name, done, spec="specs/001-demo"):
        self.branch(name, {f"{spec}/tasks.md": tasks_text(done), f"{spec}/spec.md": "spec\n"})

    def drill(self):
        self.lane_branch("AID-4-rebuild", 2)
        self.lane_branch("AID-9-finished", 4, "specs/002-done")
        self.branch("crash/aid-4/20261218T201530Z", {"src/app.py": "half\n"})
        self.branch("stray-experiment", {"notes.txt": "scratch\n"})
        self.prs.write_text(
            json.dumps([{"headRefName": "AID-9-finished", "number": 12, "state": "MERGED"}]), encoding="utf-8"
        )

    def clone(self):
        git(self.base, "clone", "-q", str(self.remote), str(self.fresh))

    def run(self, rebuild, *extra, runner=subprocess.run, items=True, prs=True):
        argv = ["--repo", str(self.fresh), "--lanes-dir", str(self.lanes), "--default-branch", "main"]
        argv += ["--items", str(self.items)] if items else []
        argv += ["--prs", str(self.prs)] if prs else []
        return rebuild.main([*argv, *extra], run=runner, now=lambda: NOW)


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


@pytest.fixture
def drilled(world):
    world.drill()
    world.clone()
    return world


def lines(capsys):
    return capsys.readouterr().out.splitlines()


def test_a_fresh_clone_lists_all_four_branches_correctly_and_writes_nothing(drilled, rebuild, capsys):
    sha = git(drilled.fresh, "rev-parse", "--short=7", "origin/AID-4-rebuild")

    assert drilled.run(rebuild) == 1, "a lane is waiting for someone to ask for it"

    assert lines(capsys) == [
        "READ prs=prs.json count=1 limit=500 truncated=no",
        f"LANE AID-4-rebuild item=AID-4 lane=aid-4 next=T003 done=2 total=4 sha={sha}",
        "HAS-PR AID-9-finished item=AID-9 pr=#12 state=merged",
        "CRASH crash/aid-4/20261218T201530Z",
        "UNPLACED stray-experiment reason=no-tasks",
        "NOTE a rebuilt lane has no allowed paths: fill them in its handoff.md,"
        " or a later crash stops with no-areas",
    ]
    assert not drilled.lanes.exists(), "listing is the default and writes nothing"
    assert git(drilled.fresh, "status", "--porcelain") == ""


def test_rebuild_recreates_only_the_first_lane_and_the_scan_and_resume_point_pick_it_up(
    drilled, rebuild, capsys
):
    assert drilled.run(rebuild, "--rebuild") == 0

    out = lines(capsys)
    assert "REBUILT AID-4-rebuild lane=aid-4" in out
    assert [p.name for p in drilled.lanes.iterdir()] == ["aid-4"]
    scan_spec = importlib.util.spec_from_file_location("scan", PACK_DIR / "scripts/resume-scan.py")
    scan = importlib.util.module_from_spec(scan_spec)
    scan_spec.loader.exec_module(scan)
    assert scan.scan(drilled.lanes, is_alive=lambda *_: False) == ["NEXT aid-4 iterate"]

    git(drilled.fresh, "switch", "-q", "-c", "AID-4-rebuild", "--track", "origin/AID-4-rebuild")
    done = subprocess.run(
        [
            sys.executable,
            str(PACK_DIR / "scripts/resume-point.py"),
            "--tasks",
            str(drilled.fresh / "specs/001-demo/tasks.md"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.stdout.strip() == "NEXT T003 done=2 total=4"


def _ledger(world, lane="aid-4"):
    return (world.lanes / lane / "ledger.md").read_text(encoding="utf-8").splitlines()


def test_the_rebuilt_ledger_says_it_was_rebuilt_and_invents_no_history(drilled, rebuild):
    sha = git(drilled.fresh, "rev-parse", "--short=7", "origin/AID-4-rebuild")

    assert drilled.run(rebuild, "--rebuild") == 0

    assert _ledger(drilled) == [
        "# Ledger: lane aid-4",
        "",
        "- 2026-12-18T21:00Z REBUILT link=iterate lane=aid-4 branch=AID-4-rebuild item=AID-4"
        f" sha={sha} next=T003 done=2 total=4 from=origin",
    ]


def test_the_rebuilt_handoff_names_the_branch_the_item_and_leaves_the_allowed_paths_empty(drilled, rebuild):
    assert drilled.run(rebuild, "--rebuild") == 0

    text = (drilled.lanes / "aid-4/handoff.md").read_text(encoding="utf-8")
    assert "- item: AID-4" in text and "branch: AID-4-rebuild" in text
    assert "- spec dir: specs/001-demo/" in text and "- allowed paths: <none>" in text
    aside_spec = importlib.util.spec_from_file_location("aside", PACK_DIR / "scripts/set-aside.py")
    aside = importlib.util.module_from_spec(aside_spec)
    aside_spec.loader.exec_module(aside)
    assert aside.areas_from_handoff(text) == [], "so a later crash stops with no-areas"
    assert aside.BRANCH_LINE.search(text).group(1) == "AID-4-rebuild", "and set-aside can read the branch"


def test_without_the_flag_it_only_lists_even_when_asked_for_nothing_else(drilled, rebuild, capsys):
    drilled.run(rebuild)

    assert not drilled.lanes.exists()
    assert not any(line.startswith("REBUILT") for line in lines(capsys))


def test_a_second_rebuild_finds_the_lane_already_known_and_changes_nothing(drilled, rebuild, capsys):
    assert drilled.run(rebuild, "--rebuild") == 0
    before = _ledger(drilled)
    capsys.readouterr()

    assert drilled.run(rebuild, "--rebuild") == 0

    assert "KNOWN AID-4-rebuild lane=aid-4" in lines(capsys)
    assert _ledger(drilled) == before


def test_a_lane_whose_handoff_names_the_branch_is_known_whatever_its_id(drilled, rebuild, capsys):
    folder = drilled.lanes / "l2-original-name"
    folder.mkdir(parents=True)
    (folder / "handoff.md").write_text("- worktree: /w   branch: AID-4-rebuild\n", encoding="utf-8")

    assert drilled.run(rebuild, "--rebuild") == 0

    assert "KNOWN AID-4-rebuild lane=l2-original-name" in lines(capsys)
    assert [p.name for p in drilled.lanes.iterdir()] == ["l2-original-name"]


def test_a_lane_whose_ledger_names_the_branch_is_known_too(drilled, rebuild, capsys):
    folder = drilled.lanes / "l2-other"
    folder.mkdir(parents=True)
    (folder / "ledger.md").write_text(
        "- 2026-12-18T10:00Z PUSHED link=iterate branch=AID-4-rebuild sha=abc1234 gate=none\n",
        encoding="utf-8",
    )

    assert drilled.run(rebuild, "--rebuild") == 0

    assert "KNOWN AID-4-rebuild lane=l2-other" in lines(capsys)


def test_a_folder_with_the_lane_id_but_another_branch_is_listed_not_overwritten(drilled, rebuild, capsys):
    folder = drilled.lanes / "aid-4"
    folder.mkdir(parents=True)
    (folder / "ledger.md").write_text("- 2026-12-18T10:00Z START link=draft\n", encoding="utf-8")

    assert drilled.run(rebuild, "--rebuild") == 1

    assert "UNPLACED AID-4-rebuild reason=lane-id-taken" in lines(capsys)
    assert (folder / "ledger.md").read_text(encoding="utf-8") == "- 2026-12-18T10:00Z START link=draft\n"


def test_a_crash_branch_is_listed_and_never_a_lane_even_with_tasks_and_the_flag(world, rebuild, capsys):
    world.branch("crash/aid-4/20261218T201530Z", {"specs/001-demo/tasks.md": tasks_text(1)})
    world.clone()

    assert world.run(rebuild, "--rebuild") == 0

    assert lines(capsys) == [
        "READ prs=prs.json count=0 limit=500 truncated=no",
        "CRASH crash/aid-4/20261218T201530Z",
    ]
    assert not world.lanes.exists()


def test_a_closed_pr_does_not_block_a_lane_and_an_open_one_does(world, rebuild, capsys):
    world.lane_branch("AID-4-rebuild", 2)
    world.lane_branch("AID-9-open", 1, "specs/002-x")
    world.prs.write_text(
        json.dumps(
            [
                {"headRefName": "AID-4-rebuild", "number": 7, "state": "CLOSED"},
                {"headRefName": "AID-9-open", "number": 8, "state": "OPEN"},
            ]
        ),
        encoding="utf-8",
    )
    world.clone()

    assert world.run(rebuild) == 1

    out = lines(capsys)
    assert any(line.startswith("LANE AID-4-rebuild ") and line.endswith("closed-pr=#7") for line in out)
    assert "HAS-PR AID-9-open item=AID-9 pr=#8 state=open" in out


def test_a_finished_branch_with_no_pr_is_listed_not_rebuilt(world, rebuild, capsys):
    world.lane_branch("AID-9-finished", 4, "specs/002-done")
    world.clone()

    assert world.run(rebuild, "--rebuild") == 0

    assert "FINISHED AID-9-finished item=AID-9 reason=no-pr" in lines(capsys)
    assert not world.lanes.exists()


def test_a_pr_list_as_long_as_its_limit_may_have_been_cut_so_no_pr_state_is_known(world, rebuild, capsys):
    world.lane_branch("AID-4-rebuild", 2)
    world.lane_branch("AID-9-finished", 4, "specs/002-done")
    world.prs.write_text(
        json.dumps(
            [
                {"headRefName": "AID-9-finished", "number": 12, "state": "MERGED"},
                {"headRefName": "elsewhere", "number": 11, "state": "OPEN"},
            ]
        ),
        encoding="utf-8",
    )
    world.clone()

    assert world.run(rebuild, "--rebuild", "--pr-limit", "2") == 1

    out = lines(capsys)
    assert out[0] == "READ prs=prs.json count=2 limit=2 truncated=yes"
    assert "PR-UNKNOWN AID-4-rebuild item=AID-4 reason=list-may-be-cut" in out
    assert "PR-UNKNOWN AID-9-finished item=AID-9 reason=list-may-be-cut" in out
    assert not world.lanes.exists(), "nothing is rebuilt on a guess"


def test_the_same_list_under_its_limit_is_trusted(world, rebuild, capsys):
    world.lane_branch("AID-9-finished", 4, "specs/002-done")
    world.prs.write_text(json.dumps([{"headRefName": "AID-9-finished", "number": 12, "state": "MERGED"}]))
    world.clone()

    assert world.run(rebuild, "--pr-limit", "2") == 0

    assert lines(capsys)[0] == "READ prs=prs.json count=1 limit=2 truncated=no"


@pytest.mark.parametrize("how", ["no-file-given", "file-missing", "not-json", "not-a-list"])
def test_without_a_usable_pr_list_no_pr_state_is_known_and_nothing_is_rebuilt(world, rebuild, capsys, how):
    world.lane_branch("AID-4-rebuild", 2)
    world.clone()
    if how == "not-json":
        world.prs.write_text("{", encoding="utf-8")
    elif how == "not-a-list":
        world.prs.write_text('{"a": 1}', encoding="utf-8")
    elif how == "file-missing":
        world.prs.unlink()

    assert world.run(rebuild, "--rebuild", prs=how != "no-file-given") == 1

    out = lines(capsys)
    assert out[0].startswith("READ prs=") is (how != "no-file-given")
    assert "PR-UNKNOWN AID-4-rebuild item=AID-4 reason=no-pr-list" in out
    assert not world.lanes.exists()


@pytest.mark.parametrize(
    "setup, reason",
    [
        ("no-item", "no-item"),
        ("item-done", "item-done"),
        ("several", "several-tasks"),
        ("no-boxes", "no-task-lines"),
    ],
)
def test_a_branch_it_cannot_place_is_listed_with_the_reason_and_left_alone(
    world, rebuild, capsys, setup, reason
):
    if setup == "no-item":
        world.lane_branch("PROJ-1-thing", 1)
    elif setup == "item-done":
        world.items.write_text("AID-4\tDone\n", encoding="utf-8")
        world.lane_branch("AID-4-old", 1)
    elif setup == "several":
        world.branch(
            "AID-4-two",
            {"specs/001-a/tasks.md": tasks_text(1), "specs/002-b/tasks.md": tasks_text(1)},
        )
    else:
        world.branch("AID-4-empty", {"specs/001-a/tasks.md": "# Tasks\nnothing to tick\n"})
    world.clone()

    assert world.run(rebuild, "--rebuild") == 0

    out = lines(capsys)
    assert any(line.startswith("UNPLACED ") and line.endswith(f"reason={reason}") for line in out), out
    assert not world.lanes.exists()


def test_with_no_items_file_nothing_has_an_item_so_nothing_is_rebuilt(world, rebuild, capsys):
    world.lane_branch("AID-4-rebuild", 2)
    world.clone()

    assert world.run(rebuild, "--rebuild", items=False) == 0

    assert "UNPLACED AID-4-rebuild reason=no-item" in lines(capsys)
    assert not world.lanes.exists()


def test_the_longest_matching_item_wins_so_a_shorter_id_does_not_steal_a_branch(world, rebuild, capsys):
    world.items.write_text("AID\tIn Progress\nAID-4\tIn Progress\n", encoding="utf-8")
    world.lane_branch("AID-4-rebuild", 2)
    world.clone()

    world.run(rebuild)

    assert any(line.startswith("LANE AID-4-rebuild item=AID-4 lane=aid-4 ") for line in lines(capsys))


def test_a_github_style_item_number_places_its_branch_and_names_its_lane(world, rebuild, capsys):
    world.items.write_text("#42\tIn Progress\n", encoding="utf-8")
    world.lane_branch("42-fix-the-thing", 1)
    world.clone()

    world.run(rebuild)

    assert any(line.startswith("LANE 42-fix-the-thing item=#42 lane=42 ") for line in lines(capsys))


def test_a_branch_name_with_odd_characters_is_listed_as_it_is_and_written_to_the_ledger_safely(
    world, rebuild, capsys
):
    odd = "AID-4-it's;\u00e9"
    world.lane_branch(odd, 2)
    world.clone()

    assert world.run(rebuild, "--rebuild") == 0

    assert any(line.startswith(f"LANE {odd} ") for line in lines(capsys))
    entry = _ledger(world)[-1]
    assert "branch=AID-4-it_s__" in entry and "'" not in entry and ";" not in entry and "\u00e9" not in entry


def test_a_remote_that_cannot_be_read_stops_before_anything_is_guessed_or_written(drilled, rebuild, capsys):
    git(drilled.fresh, "remote", "set-url", "origin", str(drilled.base / "gone.git"))

    assert drilled.run(rebuild, "--rebuild") == 3

    assert lines(capsys) == ["STOP remote-unreachable"]
    assert not drilled.lanes.exists()


def _files_under(base):
    """Every path under `base` that is not git's own state, so a file written anywhere shows up."""
    return sorted(str(path.relative_to(base)) for path in base.rglob("*") if ".git" not in path.parts)


def test_a_fetch_that_times_out_is_the_same_stop_as_an_unreachable_remote_and_writes_nothing(
    drilled, rebuild, capsys
):
    calls = []

    def stalled(argv, *args, **kwargs):
        calls.append((list(argv), kwargs.get("timeout")))
        if "fetch" in argv:
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return subprocess.run(argv, *args, **kwargs)

    before = _files_under(drilled.base)

    assert drilled.run(rebuild, "--rebuild", runner=stalled) == 3

    assert lines(capsys) == ["STOP remote-unreachable"]
    assert calls[-1] == (["git", "fetch", "--prune", "origin"], rebuild.FETCH_TIMEOUT), "nothing ran after it"
    assert _files_under(drilled.base) == before
    assert not drilled.lanes.exists()


def test_a_default_branch_the_remote_does_not_have_is_a_usage_error(drilled, rebuild, capsys):
    argv = ["--repo", str(drilled.fresh), "--lanes-dir", str(drilled.lanes), "--default-branch", "nope"]

    assert rebuild.main(argv) == 2

    assert "no such branch" in capsys.readouterr().err


def test_a_directory_that_is_not_a_repository_is_a_usage_error(rebuild, tmp_path, capsys):
    argv = ["--repo", str(tmp_path), "--lanes-dir", str(tmp_path / "lanes"), "--default-branch", "main"]

    assert rebuild.main(argv) == 2

    assert "not a git repository" in capsys.readouterr().err


ALLOWED = {"fetch", "for-each-ref", "rev-parse", "diff", "show", "ls-remote"}


def test_the_script_only_reads_the_remote_and_runs_no_command_that_could_change_it(drilled, rebuild):
    calls = []

    def spy(argv, *args, **kwargs):
        calls.append(list(argv))
        return subprocess.run(argv, *args, **kwargs)

    assert drilled.run(rebuild, "--rebuild", runner=spy) == 0

    assert calls and all(argv[0] == "git" for argv in calls)
    for argv in calls:
        subcommand = next(part for part in argv[1:] if not part.startswith("-"))
        assert subcommand in ALLOWED, argv
        assert "--delete" not in argv and "-d" not in argv and "-D" not in argv, argv
    fetches = [argv for argv in calls if "fetch" in argv]
    assert fetches == [["git", "fetch", "--prune", "origin"]]
    heads = git(drilled.fresh, "ls-remote", "--heads", "origin")
    assert "AID-4-rebuild" in heads and "stray-experiment" in heads, "the remote still has every branch"


def test_a_run_writes_only_under_the_lanes_folder_and_commits_nothing(drilled, rebuild):
    head = git(drilled.fresh, "rev-parse", "HEAD")
    before = git(drilled.fresh, "for-each-ref", "refs/heads")

    assert drilled.run(rebuild, "--rebuild") == 0

    assert git(drilled.fresh, "rev-parse", "HEAD") == head
    assert git(drilled.fresh, "for-each-ref", "refs/heads") == before
    assert git(drilled.fresh, "status", "--porcelain", "--untracked-files=all").splitlines() == [
        "?? .specify/aididit/lanes/aid-4/handoff.md",
        "?? .specify/aididit/lanes/aid-4/ledger.md",
    ]


def test_the_script_runs_as_a_program(drilled):
    tail = ["--default-branch", "main", "--items", str(drilled.items), "--prs", str(drilled.prs)]
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", str(drilled.fresh), "--lanes-dir", str(drilled.lanes), *tail],
        capture_output=True,
        text=True,
        env=GIT_ENV,
        check=False,
    )

    assert done.returncode == 1 and done.stdout.startswith("READ prs=prs.json")


def test_every_exit_code_has_a_meaning(rebuild):
    assert set(rebuild.EXIT_MEANINGS) == {0, 1, 2, 3}


def test_blank_and_tabless_lines_in_the_items_file_and_junk_in_the_pr_list_are_ignored(
    world, rebuild, capsys
):
    world.items.write_text("\n   \nAID-4\tIn Progress\n\t\nAID-4 without a tab\n", encoding="utf-8")
    world.prs.write_text(json.dumps(["junk", {"number": 3}, {"headRefName": 5}, 7]), encoding="utf-8")
    world.lane_branch("AID-4-rebuild", 2)
    world.clone()

    assert world.run(rebuild) == 1

    out = lines(capsys)
    assert out[0] == "READ prs=prs.json count=4 limit=500 truncated=no"
    assert any(line.startswith("LANE AID-4-rebuild item=AID-4 ") for line in out)


def test_a_lane_folder_with_no_branch_in_it_names_no_branch(drilled, rebuild, capsys):
    (drilled.lanes / "l1-empty").mkdir(parents=True)
    (drilled.lanes / "l2-no-branch").mkdir()
    (drilled.lanes / "l2-no-branch/handoff.md").write_text("# Handoff\n- item: x\n", encoding="utf-8")
    (drilled.lanes / "l2-no-branch/ledger.md").write_text(
        "- 2026-12-18T10:00Z START link=draft\n", encoding="utf-8"
    )

    assert drilled.run(rebuild, "--rebuild") == 0

    assert "REBUILT AID-4-rebuild lane=aid-4" in lines(capsys)


def test_a_rebuilt_lane_for_a_branch_with_odd_characters_is_known_the_second_time(world, rebuild, capsys):
    odd = "AID-4-it's;\u00e9"
    world.lane_branch(odd, 2)
    world.clone()
    assert world.run(rebuild, "--rebuild") == 0
    capsys.readouterr()

    assert world.run(rebuild, "--rebuild") == 0

    assert f"KNOWN {odd} lane=aid-4" in lines(capsys)


def test_a_branch_is_not_blamed_for_what_the_default_branch_did_after_it_left(world, rebuild, capsys):
    world.lane_branch("AID-4-rebuild", 2)
    world.write(world.old, "specs/000-merged/tasks.md", tasks_text(4) + "- [X] T005 added on main later\n")
    git(world.old, "add", "-A")
    git(world.old, "commit", "-q", "-m", "main moves on")
    git(world.old, "push", "-q", "origin", "main")
    world.clone()

    assert world.run(rebuild) == 1

    out = lines(capsys)
    assert any(line.startswith("LANE AID-4-rebuild ") for line in out), out
    assert not any("several-tasks" in line for line in out)


def test_an_item_id_does_not_claim_a_branch_whose_name_only_starts_with_the_same_characters(
    world, rebuild, capsys
):
    world.lane_branch("AID-40-other", 1)
    world.clone()

    assert world.run(rebuild) == 0

    assert "UNPLACED AID-40-other reason=no-item" in lines(capsys)


def test_a_branch_deleted_on_the_remote_is_no_longer_listed(world, rebuild, capsys):
    world.lane_branch("AID-4-rebuild", 2)
    world.branch("stray-gone", {"notes.txt": "x\n"})
    world.clone()
    git(world.old, "push", "-q", "origin", "--delete", "stray-gone")

    world.run(rebuild)

    out = lines(capsys)
    assert not any("stray-gone" in line for line in out)
    assert any(line.startswith("LANE AID-4-rebuild ") for line in out)
