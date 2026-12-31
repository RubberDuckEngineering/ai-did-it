"""Feature: a lane that crashed with unsaved changes sets them aside and carries on.

Until now any uncommitted change stopped a lane for a human, so a crash that left half-written files turned
a five-minute hiccup into an idle lane. `scripts/set-aside.py` runs when the resume scan says a link was cut
off. These tests run it against real git, a bare repository as the remote, and real push-branch.py
processes. Nothing here touches a hosted service.

Acceptance criteria
- Given a link was cut off with unsaved changes inside its allowed areas, when it is resumed, then they are
  committed on a branch crash/<lane>/<utc>, the tree is clean on the lane's branch, and the branch is pushed
  through push-branch.py with its gates.
- Given changes outside the areas, a symlink, a submodule, an operation in progress, or any change with no
  crash on record, when it is resumed, then it stops and asks and nothing is moved.
- Given a gate fails, when the crash branch is pushed, then nothing is pushed, the branch stays local, and
  the lane stops. Given the remote is unreachable, then the branch is pending and the lane carries on.

Constraints
- Never lose data: the commit and its SHA in the ledger exist before the lane's tree is touched again; no
  `git clean`, `reset`, `stash` or `checkout` ever runs; ignored files are never swept up.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime

import pytest

from aididit._pack import PACK_DIR

SCRIPT = PACK_DIR / "scripts/set-aside.py"
LANE = "l3-demo"
BRANCH = "feat/crash-demo"
AREAS = "src/**, tests/**, specs/**"
NOW = datetime(2026, 12, 18, 20, 15, 30, tzinfo=UTC)
CRASH = f"crash/{LANE}/20261218T201530Z"
TOKEN = "AK" + "IA" + "Q" * 16
SCANNER = (
    "import pathlib, re, sys\n"
    "hits = [p for p in pathlib.Path('.').rglob('*') if p.is_file() and '.git' not in p.parts\n"
    "        and re.search('AK' + 'IA[0-9A-Z]{16}', p.read_text(errors='ignore'))]\n"
    "for p in hits:\n"
    "    print('found a credential in', p, file=sys.stderr)\n"
    "sys.exit(1 if hits else 0)\n"
)
GATE_OK = [sys.executable, "-c", "import sys; sys.exit(0)"]
GATE_SCAN = [sys.executable, "-c", SCANNER]
GATE_FAIL = [sys.executable, "-c", "import sys; print('SECRET-OUTPUT'); sys.exit(7)"]
GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
    "GIT_TERMINAL_PROMPT": "0",
}
ENTRY = re.compile(r"^- \S+ (?P<kind>[A-Z]+) (?P<rest>.*)$")


def git(cwd, *args, check=True):
    done = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", env=GIT_ENV, check=False
    )
    assert not check or done.returncode == 0, done.stderr
    return done.stdout.strip()


def write(root, name, text="x\n"):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture(autouse=True)
def git_identity(monkeypatch):
    """The script's own git calls (and the push script's) inherit the environment, as they do in a lane."""
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(name, GIT_ENV[name])
    for name in ("GIT_SSH_COMMAND", "GIT_SSH"):
        monkeypatch.delenv(name, raising=False)


def _push_module():
    spec = importlib.util.spec_from_file_location(
        "aididit.pack.scripts.push_branch_for_test", PACK_DIR / "scripts/push-branch.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def aside():
    spec = importlib.util.spec_from_file_location("aididit.pack.scripts.set_aside", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Box:
    """A bare remote, a primary checkout on the lane's branch, and the lane's runtime files."""

    def __init__(self, base, aside, *, gates=(GATE_OK,), crashed=True, areas=AREAS, worktree=False):
        self.aside, self.base = aside, base
        self.remote = base / "remote.git"
        self.primary = base / "primary"
        git(base, "init", "-q", "--bare", "-b", "main", str(self.remote))
        self.primary.mkdir()
        git(self.primary, "init", "-q", "-b", "main")
        git(self.primary, "remote", "add", "origin", str(self.remote))
        write(self.primary, ".gitignore", "*.log\n")
        for name in ("src/app.py", "src/keep.txt", "tests/test_app.py", "docs/guide.md", "outside.txt"):
            write(self.primary, name, f"{name}\n")
        write(self.primary, "specs/001-demo/tasks.md", "- [X] T001 a\n- [ ] T002 b\n")
        git(self.primary, "add", "-A")
        git(self.primary, "commit", "-q", "-m", "init")
        git(self.primary, "push", "-q", "origin", "main")
        git(self.primary, "switch", "-q", "-c", BRANCH)
        git(self.primary, "push", "-q", "-u", "origin", BRANCH)
        self.lane_dir = self.primary / ".specify/aididit/lanes" / LANE
        self.ledger = self.lane_dir / "ledger.md"
        self.work = self.primary
        if worktree:
            git(self.primary, "switch", "-q", "main")
            self.work = base / "lane-worktree"
            git(self.primary, "worktree", "add", "-q", str(self.work), BRANCH)
        self.config = base / "config.yml"
        self.set_gates(gates)
        self.write_handoff(areas)
        self.write_ledger(crashed)
        write(self.primary, ".specify/aididit/board.md", "# Board\n")

    def set_gates(self, gates, allow_ungated=False):
        self.config.write_text(
            f"push:\n  gates: {json.dumps([list(g) for g in gates])}\n"
            f"  allow_ungated: {str(allow_ungated).lower()}\n"
        )

    def write_handoff(self, areas, branch=BRANCH):
        line = f"- allowed paths: {areas}\n" if areas is not None else ""
        write(
            self.lane_dir,
            "handoff.md",
            f"# Handoff: lane {LANE}, draft -> iterate\n\n## Lane\n"
            f"- worktree: {self.work}   branch: {branch}\n{line}",
        )

    def write_ledger(self, crashed):
        lines = [
            "# Ledger",
            "- 2026-12-18T20:00Z START link=draft",
            "- 2026-12-18T20:01Z FINISH link=draft outcome=handoff",
        ]
        lines.append("- 2026-12-18T20:02Z START link=iterate")
        if not crashed:
            lines.append("- 2026-12-18T20:09Z FINISH link=iterate outcome=handoff")
        self.ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def entries(self):
        return [
            m.groupdict() for m in map(ENTRY.match, self.ledger.read_text(encoding="utf-8").splitlines()) if m
        ]

    def kinds(self):
        return [e["kind"] for e in self.entries()]

    def run(self, *extra, runner=subprocess.run, now=NOW):
        argv = [
            "--lane", LANE, "--repo", str(self.work), "--ledger", str(self.ledger),
            "--config", str(self.config), *extra,
        ]  # fmt: skip
        return self.aside.main(argv, run=runner, now=lambda: now)

    def status(self):
        return git(self.work, "status", "--porcelain", "--ignored", "--untracked-files=all")

    def dirty(self):
        lines = git(self.work, "status", "--porcelain", "--untracked-files=all").splitlines()
        return [line for line in lines if ".specify/" not in line]

    def crash_files(self, name=CRASH):
        out = git(self.work, "diff", "--name-status", "--no-renames", f"{BRANCH}..{name}")
        return sorted(out.splitlines())

    def remote_heads(self):
        out = git(self.work, "ls-remote", "--heads", str(self.remote))
        return {line.split("refs/heads/")[1]: line.split()[0] for line in out.splitlines()}

    def leave_inside(self):
        """A crash mid-task: a modified file, a deleted one, a new one in a new folder, a staged new one."""
        write(self.work, "src/app.py", "half written\n")
        (self.work / "src/keep.txt").unlink()
        write(self.work, "src/new/deep/mod.py", "new\n")
        write(self.work, "tests/test_new.py", "staged\n")
        git(self.work, "add", "tests/test_new.py")


@pytest.fixture
def box(tmp_path, aside):
    return Box(tmp_path, aside)


def _names(lines):
    keep = [line for line in lines if line.strip() and not line.startswith("!!") and ".specify" not in line]
    return [line.split(maxsplit=1)[1] for line in keep]


def stopped(box, capsys, code, reason):
    out = capsys.readouterr().out
    assert code == 3, out
    assert out.startswith(f"STOP {reason}"), out
    return out


def test_a_clean_tree_has_nothing_to_set_aside(box, capsys):
    before = box.status()

    assert box.run() == 0

    assert capsys.readouterr().out.strip() == "CLEAN"
    assert box.status() == before and box.kinds() == ["START", "FINISH", "START"]


def test_the_runtime_files_alone_are_not_leftovers(box, capsys):
    write(box.primary, ".specify/aididit/lanes/other/ledger.md", "- x\n")
    write(box.primary, ".specify/aididit/board.md", "# Board\nchanged\n")

    assert box.run() == 0

    assert capsys.readouterr().out.strip() == "CLEAN"


def test_leftovers_inside_the_areas_are_committed_pushed_and_the_tree_is_left_clean(box, capsys):
    base = git(box.work, "rev-parse", "HEAD")
    write(box.work, "ignored.log", "may hold a secret\n")
    box.leave_inside()

    assert box.run() == 0

    out = capsys.readouterr().out
    sha = git(box.work, "rev-parse", CRASH)
    assert out.strip() == f"SETASIDE branch={CRASH} sha={sha} base={base} files=4 pushed=yes"
    assert box.crash_files() == [
        "A\tsrc/new/deep/mod.py",
        "A\ttests/test_new.py",
        "D\tsrc/keep.txt",
        "M\tsrc/app.py",
    ]
    assert git(box.work, "branch", "--show-current") == BRANCH
    assert box.dirty() == []
    assert box.remote_heads()[CRASH] == sha
    assert git(box.work, "rev-parse", BRANCH) == base
    assert (box.work / "ignored.log").read_text(encoding="utf-8") == "may hold a secret\n"
    assert "ignored.log" not in git(box.work, "ls-tree", "-r", "--name-only", CRASH)
    kinds = box.kinds()
    assert kinds[-2:] == ["SETASIDE", "PUSHED"]
    [setaside] = [e for e in box.entries() if e["kind"] == "SETASIDE"]
    assert f"branch={CRASH} sha={sha} base={base} files=4" in setaside["rest"]
    assert "link=iterate" in setaside["rest"] and f"lane={LANE}" in setaside["rest"]


def test_the_ledger_holds_the_sha_before_the_lane_tree_is_touched_again_and_nothing_destructive_runs(box):
    box.leave_inside()
    calls, at_switch_back = [], []

    def spy(argv, *args, **kwargs):
        calls.append(list(argv))
        if argv[:2] == ["git", "switch"] and argv[2:3] == [BRANCH]:
            at_switch_back.append(box.ledger.read_text(encoding="utf-8"))
        return subprocess.run(argv, *args, **kwargs)

    assert box.run(runner=spy) == 0

    [ledger_then] = at_switch_back
    sha = git(box.work, "rev-parse", CRASH)
    assert "SETASIDE" in ledger_then and f"sha={sha}" in ledger_then
    forbidden = {"clean", "reset", "stash", "checkout", "restore", "rm", "gc", "prune", "--force", "-f", "-D"}
    for argv in calls:
        subcommand = next(part for part in argv[1:] if not part.startswith("-"))
        if subcommand == "worktree":
            continue  # the script's own temporary worktree: added, removed (forced, it is ours), pruned
        assert subcommand not in forbidden and not {"--force", "-f", "-D"} & set(argv), argv
        if "add" in argv[1:3] and argv[1] != "worktree":
            assert "--literal-pathspecs" in argv and "-A" in argv and "." not in argv, argv


NO_WINDOWS = pytest.mark.skipif(sys.platform == "win32", reason="Windows forbids * ? : in a file name")


@pytest.mark.parametrize(
    "name",
    [
        "src/a b.py",
        "src/-dash.py",
        pytest.param("src/[1]*.py", marks=NO_WINDOWS),
        pytest.param("src/q?.py", marks=NO_WINDOWS),
        pytest.param("src/:(top)x.py", marks=NO_WINDOWS),
    ],
)
def test_a_name_with_spaces_or_wildcards_is_set_aside_as_itself(box, name):
    write(box.work, name, "odd\n")
    write(box.work, "src/other.py", "other\n")
    box.set_gates([GATE_OK])

    assert box.run() == 0

    assert box.crash_files() == sorted([f"A\t{name}", "A\tsrc/other.py"])
    assert box.dirty() == []


def test_a_rename_inside_the_areas_is_set_aside_with_both_names(box):
    git(box.work, "mv", "src/app.py", "src/renamed.py")

    assert box.run() == 0

    assert box.crash_files() == ["A\tsrc/renamed.py", "D\tsrc/app.py"]
    assert box.dirty() == []


def test_a_rename_that_leaves_the_areas_stops_and_asks(box, capsys):
    git(box.work, "mv", "src/app.py", "docs/app.py")
    before = box.status()

    out = stopped(box, capsys, box.run(), "outside-areas")

    assert "docs/app.py (outside-areas)" in out
    assert box.status() == before


def test_a_dirty_tree_with_no_crash_on_record_is_the_old_stop_and_nothing_moves(box, capsys):
    box.write_ledger(crashed=False)
    box.leave_inside()
    before = box.status()

    stopped(box, capsys, box.run(), "no-crash")

    assert box.status() == before
    assert git(box.work, "branch", "--list", "crash/*") == ""
    assert box.entries()[-1]["kind"] == "SETASIDESTOP" and "reason=no-crash" in box.entries()[-1]["rest"]


def test_an_empty_ledger_is_no_crash_either(box, capsys):
    box.ledger.write_text("# Ledger\n", encoding="utf-8")
    box.leave_inside()

    stopped(box, capsys, box.run(), "no-crash")


@pytest.mark.parametrize(
    "leftover", ["docs/guide.md", "outside.txt", "new-top-level.txt", ".github/workflows/x.yml"]
)
def test_a_leftover_outside_the_areas_stops_and_asks_and_moves_nothing(box, capsys, leftover):
    write(box.work, leftover, "stray\n")
    before = box.status()

    out = stopped(box, capsys, box.run(), "outside-areas")

    assert leftover in out
    assert box.status() == before
    assert git(box.work, "branch", "--list", "crash/*") == ""
    assert box.kinds()[-1] == "SETASIDESTOP"


def test_a_tree_with_changes_inside_and_outside_moves_nothing(box, capsys):
    box.leave_inside()
    write(box.work, "docs/guide.md", "edited\n")
    before = box.status()

    out = stopped(box, capsys, box.run(), "outside-areas")

    assert "docs/guide.md" in out and "src/app.py" not in out
    assert box.status() == before
    assert git(box.work, "branch", "--list", "crash/*") == ""
    assert BRANCH in box.remote_heads() and CRASH not in box.remote_heads()


def test_with_no_allowed_paths_anywhere_everything_is_outside(box, capsys):
    box.write_handoff(None)
    box.leave_inside()
    before = box.status()

    out = stopped(box, capsys, box.run(), "no-areas")

    assert "src/app.py (no-areas)" in out
    assert box.status() == before


def test_the_kickoff_line_is_used_when_the_handoff_names_no_paths(box):
    box.write_handoff(None)
    write(box.lane_dir, "ideate.prompt.md", "Worktree: x\nAllowed paths: src/**, tests/**\nMerge: human\n")
    box.leave_inside()

    assert box.run() == 0

    assert box.dirty() == []


def test_a_handoff_line_with_only_a_placeholder_falls_back_to_the_kickoff(box):
    box.write_handoff("<globs>")
    write(box.lane_dir, "ideate.prompt.md", "Allowed paths: src/**, tests/**\n")
    box.leave_inside()

    assert box.run() == 0


def test_a_symlink_leftover_is_outside_even_inside_an_allowed_folder(box, capsys):
    try:
        os.symlink("../outside.txt", box.work / "src/link.txt")
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create symlinks here")
    before = box.status()

    out = stopped(box, capsys, box.run(), "outside-areas")

    assert "src/link.txt" in out and "symlink" in out
    assert box.status() == before


def test_a_file_under_a_symlinked_folder_that_points_outside_the_repo_is_outside(box, capsys, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    try:
        os.symlink(elsewhere, box.work / "src/linked")
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create symlinks here")

    stopped(box, capsys, box.run(), "outside-areas")


def test_a_staged_symlink_entry_is_outside_without_needing_a_real_symlink(box, capsys):
    blob = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"],
        cwd=box.work,
        input="../x",
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=GIT_ENV,
    ).stdout.strip()
    git(box.work, "update-index", "--add", "--cacheinfo", f"120000,{blob},src/staged-link")

    out = stopped(box, capsys, box.run(), "outside-areas")

    assert "src/staged-link" in out and "symlink" in out


def test_a_submodule_change_is_outside(box, capsys):
    head = git(box.work, "rev-parse", "HEAD")
    git(box.work, "update-index", "--add", "--cacheinfo", f"160000,{head},src/sub")

    out = stopped(box, capsys, box.run(), "outside-areas")

    assert "src/sub" in out and "submodule" in out


def test_a_nested_repository_is_outside(box, capsys):
    nested = box.work / "src/nested"
    nested.mkdir()
    git(nested, "init", "-q")
    write(nested, "f.txt")

    out = stopped(box, capsys, box.run(), "outside-areas")

    assert "src/nested/ (nested-repository)" in out


@pytest.mark.parametrize(
    "marker",
    ["MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG", "rebase-merge/x", "rebase-apply/x"],
)
def test_an_operation_in_progress_stops_and_asks_and_moves_nothing(box, capsys, marker):
    box.leave_inside()
    gitdir = box.work / git(box.work, "rev-parse", "--git-dir")
    write(gitdir, marker, "x\n")
    before = box.status()

    stopped(box, capsys, box.run(), "operation-in-progress")

    assert box.status() == before


def test_a_stale_index_lock_stops_and_asks(box, capsys):
    box.leave_inside()
    write(box.work / git(box.work, "rev-parse", "--git-dir"), "index.lock", "")

    stopped(box, capsys, box.run(), "index-lock")


def test_the_wrong_branch_a_detached_head_and_an_unknown_branch_stop_and_ask(box, capsys):
    box.leave_inside()
    box.write_handoff(AREAS, branch="feat/somewhere-else")
    stopped(box, capsys, box.run(), "branch-mismatch")

    box.write_handoff(AREAS, branch=BRANCH)
    git(box.work, "switch", "-q", "--detach")
    stopped(box, capsys, box.run(), "detached-head")

    git(box.work, "switch", "-q", BRANCH)
    write(box.lane_dir, "handoff.md", "# Handoff\n- allowed paths: src/**, tests/**\n")
    stopped(box, capsys, box.run(), "no-branch")
    assert box.run("--branch", BRANCH) == 0


def test_a_crash_branch_name_that_already_exists_stops_and_asks(box, capsys):
    box.leave_inside()
    git(box.work, "branch", CRASH)
    stopped(box, capsys, box.run(), "branch-exists")

    git(box.work, "branch", "-D", CRASH)
    git(box.work, "push", "-q", "origin", f"{BRANCH}:refs/heads/{CRASH}")
    git(box.work, "fetch", "-q", "origin")
    stopped(box, capsys, box.run(), "branch-exists")
    assert box.dirty() != []


def test_a_link_cut_off_twice_and_a_link_still_running_are_not_touched(box, capsys, aside):
    box.leave_inside()
    box.ledger.write_text(
        "- 2026-12-18T20:02Z START link=iterate\n- 2026-12-18T20:05Z START link=iterate\n", encoding="utf-8"
    )
    stopped(box, capsys, box.run(), "cut-off-twice")

    boot = aside.scan._boot_id()
    if not boot:
        pytest.skip("no boot marker on this platform")
    box.ledger.write_text(
        f"- 2026-12-18T20:02Z SPAWNED lane={LANE} link=iterate pid={os.getpid()} boot={boot}\n"
        "- 2026-12-18T20:02Z START link=iterate\n",
        encoding="utf-8",
    )
    stopped(box, capsys, box.run(), "link-running")


def test_a_gate_that_fails_leaves_the_branch_local_and_stops_the_lane(box, capsys):
    box.set_gates([GATE_FAIL])
    box.leave_inside()

    assert box.run() == 4

    out = capsys.readouterr()
    sha = git(box.work, "rev-parse", CRASH)
    assert f"sha={sha}" in out.out and "pushed=no" in out.out
    assert "SECRET-OUTPUT" not in out.out + out.err
    assert CRASH not in box.remote_heads()
    assert box.dirty() == [] and git(box.work, "branch", "--show-current") == BRANCH
    assert box.kinds()[-2:] == ["SETASIDE", "PUSHBLOCKED"]
    assert "reason=gate-failed" in box.entries()[-1]["rest"]


def test_with_no_gate_the_set_aside_stays_local_until_the_project_sets_one(box, capsys):
    box.set_gates([])
    box.leave_inside()

    assert box.run() == 4

    assert "pushed=no" in capsys.readouterr().out
    assert CRASH not in box.remote_heads() and git(box.work, "rev-parse", "--verify", CRASH)
    assert "reason=no-gate" in box.entries()[-1]["rest"]


def test_a_planted_secret_in_the_leftovers_is_never_pushed(box, capsys):
    box.set_gates([GATE_SCAN])
    write(box.work, "src/config.py", f"KEY = '{TOKEN}'\n")

    assert box.run() == 4

    out = capsys.readouterr()
    assert TOKEN not in out.out + out.err
    assert CRASH not in box.remote_heads()
    assert box.dirty() == []
    assert TOKEN in git(box.work, "show", f"{CRASH}:src/config.py"), (
        "the leftover is kept, locally, on the crash branch"
    )
    assert box.kinds()[-1] == "PUSHBLOCKED"


def test_gates_see_only_the_leftover_commit_and_the_leftover_tree(box, tmp_path):
    seen = tmp_path / "seen.txt"
    probe = (
        "import os, pathlib, subprocess, sys\n"
        "cmd = ['git', 'rev-parse', '--abbrev-ref', 'HEAD']\n"
        "head = subprocess.run(cmd, capture_output=True, text=True).stdout.strip()\n"
        "there = pathlib.Path('src/new/deep/mod.py').exists()\n"
        "seen = [os.environ['AIDIDIT_PUSH_RANGE'], head, str(there)]\n"
        "pathlib.Path(sys.argv[1]).write_text('|'.join(seen))\n"
    )
    box.set_gates([[sys.executable, "-c", probe, str(seen)]])
    base = git(box.work, "rev-parse", "HEAD")
    box.leave_inside()

    assert box.run() == 0

    assert seen.read_text(encoding="utf-8") == f"{base}..{CRASH}|{CRASH}|True"
    assert git(box.work, "worktree", "list", "--porcelain").count("worktree ") == 1, (
        "the temporary worktree is gone"
    )


def test_an_unreachable_remote_leaves_the_branch_pending_and_the_lane_carries_on(box, capsys, tmp_path):
    good = str(box.remote)
    git(box.work, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    box.leave_inside()

    assert box.run() == 0

    assert capsys.readouterr().out.strip().endswith("files=4 pushed=pending")
    assert box.kinds()[-2:] == ["SETASIDE", "PUSHFAIL"]
    assert box.dirty() == []

    assert box.run("--report") == 0
    assert (
        capsys.readouterr().out.strip()
        == f"CRASHBRANCH {CRASH} sha={git(box.work, 'rev-parse', CRASH)} pushed=no"
        " local only, not yet saved off the box"
    )

    git(box.work, "remote", "set-url", "origin", good)
    assert box.run("--push-pending") == 0
    assert capsys.readouterr().out.strip() == f"PUSHED {CRASH}"
    assert box.remote_heads()[CRASH] == git(box.work, "rev-parse", CRASH)
    assert box.kinds()[-1] == "PUSHED"

    assert box.run("--push-pending") == 0
    assert capsys.readouterr().out == ""
    assert box.run("--report") == 0
    assert (
        capsys.readouterr().out.strip()
        == f"CRASHBRANCH {CRASH} sha={git(box.work, 'rev-parse', CRASH)} pushed=yes"
    )


def test_a_pending_branch_whose_gate_now_fails_stops_the_lane(box, capsys, tmp_path):
    good = str(box.remote)
    git(box.work, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    box.leave_inside()
    assert box.run() == 0
    git(box.work, "remote", "set-url", "origin", good)
    box.set_gates([GATE_FAIL])
    capsys.readouterr()

    assert box.run("--push-pending") == 4

    assert capsys.readouterr().out.strip() == f"BLOCKED {CRASH}"
    assert CRASH not in box.remote_heads()


def test_with_nothing_set_aside_the_report_and_the_pending_push_say_nothing(box, capsys):
    assert box.run("--report") == 0
    assert box.run("--push-pending") == 0
    assert capsys.readouterr().out == ""


def test_a_lane_in_its_own_worktree_is_handled_with_the_ledger_in_the_primary_checkout(
    tmp_path, aside, capsys
):
    box = Box(tmp_path, aside, worktree=True)
    box.leave_inside()

    assert box.run() == 0

    assert box.work != box.primary
    assert box.dirty() == [] and git(box.work, "branch", "--show-current") == BRANCH
    assert box.remote_heads()[CRASH] == git(box.work, "rev-parse", CRASH)
    assert "SETASIDE" in box.kinds()


def test_a_commit_that_fails_loses_nothing_and_stops(box, capsys):
    box.leave_inside()
    before = box.status()

    def broken(argv, *args, **kwargs):
        if "commit" in argv[1:3]:
            return subprocess.CompletedProcess(argv, 1, "", "fatal: no identity")
        return subprocess.run(argv, *args, **kwargs)

    stopped(box, capsys, box.run(runner=broken), "commit-failed")

    assert git(box.work, "branch", "--show-current") == BRANCH
    assert git(box.work, "branch", "--list", "crash/*") == ""
    assert sorted(_names(box.dirty())) == sorted(_names(before.splitlines()))
    assert (box.work / "src/new/deep/mod.py").read_text(encoding="utf-8") == "new\n"


def test_a_failed_switch_back_leaves_the_leftovers_safe_on_the_crash_branch_and_says_so(box, capsys):
    box.leave_inside()

    def broken(argv, *args, **kwargs):
        if argv[:3] == ["git", "switch", BRANCH]:
            return subprocess.CompletedProcess(argv, 1, "", "error: cannot switch")
        return subprocess.run(argv, *args, **kwargs)

    code = box.run(runner=broken)

    out = capsys.readouterr().out
    assert code == 3 and out.startswith("STOP switch-failed") and CRASH in out
    assert "SETASIDE" in box.kinds()


def test_a_switch_that_cannot_create_the_branch_moves_nothing(box, capsys):
    box.leave_inside()
    before = box.status()

    def broken(argv, *args, **kwargs):
        if argv[:3] == ["git", "switch", "-c"]:
            return subprocess.CompletedProcess(argv, 1, "", "fatal: cannot lock ref")
        return subprocess.run(argv, *args, **kwargs)

    stopped(box, capsys, box.run(runner=broken), "branch-failed")

    assert box.status() == before


def test_the_script_refuses_a_directory_that_is_not_a_repository_and_a_bad_lane_id(
    box, aside, tmp_path, capsys
):
    plain = tmp_path / "plain"
    plain.mkdir()
    ledger = plain / "ledger.md"

    assert aside.main(["--lane", LANE, "--repo", str(plain), "--ledger", str(ledger)]) == 2
    assert "not a git repository" in capsys.readouterr().err
    assert aside.main(["--lane", "Bad Lane", "--repo", str(box.work), "--ledger", str(box.ledger)]) == 2
    assert "lane id" in capsys.readouterr().err
    assert not ledger.exists()


def test_every_exit_code_has_a_meaning(aside):
    assert set(aside.EXIT_MEANINGS) == {0, 2, 3, 4}


def test_the_script_runs_as_a_program(box):
    box.leave_inside()
    tail = ["--ledger", str(box.ledger), "--config", str(box.config)]

    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--lane", LANE, "--repo", str(box.work), *tail],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=GIT_ENV,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("SETASIDE branch=crash/l3-demo/")
    assert box.remote_heads()[done.stdout.split("branch=")[1].split()[0]]


def test_a_staged_deletion_is_set_aside(box):
    git(box.work, "rm", "-q", "src/keep.txt")

    assert box.run() == 0

    assert box.crash_files() == ["D\tsrc/keep.txt"]
    assert box.dirty() == [] and (box.work / "src/keep.txt").exists(), "the lane's tree has the file back"


def test_a_conflicted_path_stops_and_asks(box, capsys):
    git(box.work, "switch", "-q", "-c", "other")
    write(box.work, "src/app.py", "other\n")
    git(box.work, "commit", "-qam", "other")
    git(box.work, "switch", "-q", BRANCH)
    write(box.work, "src/app.py", "mine\n")
    git(box.work, "commit", "-qam", "mine")
    git(box.work, "merge", "-q", "other", check=False)
    (box.work / git(box.work, "rev-parse", "--git-dir") / "MERGE_HEAD").unlink(missing_ok=True)

    stopped(box, capsys, box.run(), "unmerged-paths")


@pytest.mark.parametrize("needle", ["--git-dir", "status"])
def test_a_git_call_that_does_not_answer_stops_and_asks(box, capsys, needle):
    box.leave_inside()

    def stuck(argv, *args, **kwargs):
        if needle in argv:
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return subprocess.run(argv, *args, **kwargs)

    assert box.run(runner=stuck) == 3

    assert capsys.readouterr().out.startswith("STOP git-timeout")
    assert git(box.work, "branch", "--list", "crash/*") == ""


@pytest.mark.skipif(sys.platform == "win32", reason="a backslash is a path separator on Windows")
def test_a_name_that_is_not_a_plain_repo_path_is_outside(box, capsys):
    write(box.work, "src/a\\b.py")

    out = stopped(box, capsys, box.run(), "outside-areas")

    assert "(unsafe-path)" in out


def test_a_path_that_is_not_a_plain_repo_path_is_unsafe_on_every_os(box, aside):
    changes = [aside.Change("??", "src\\a.py", None), aside.Change(" M", "../x.py", None)]

    outside = aside.classify(subprocess.run, box.work, changes, ["**"])

    assert outside == [("src\\a.py", "unsafe-path"), ("../x.py", "unsafe-path")]


def test_a_path_that_resolves_outside_the_repository_without_a_symlink_is_outside(box, capsys, monkeypatch):
    real = os.path.realpath

    def moved(path, *args, **kwargs):
        if str(path).replace("\\", "/").endswith("src/app.py"):
            return "/elsewhere/app.py"
        return real(path, *args, **kwargs)

    box.leave_inside()
    monkeypatch.setattr(os.path, "realpath", moved)

    out = stopped(box, capsys, box.run(), "outside-areas")

    assert "src/app.py (outside-repository)" in out


def test_a_temporary_worktree_that_cannot_be_made_leaves_the_branch_local_and_stops(box, capsys):
    box.leave_inside()

    def broken(argv, *args, **kwargs):
        if argv[1:3] == ["worktree", "add"]:
            return subprocess.CompletedProcess(argv, 1, "", "fatal: no")
        return subprocess.run(argv, *args, **kwargs)

    assert box.run(runner=broken) == 4

    assert "pushed=no" in capsys.readouterr().out
    assert box.dirty() == [] and CRASH not in box.remote_heads()


def test_a_crash_branch_someone_deleted_is_reported_not_skipped(box, capsys, tmp_path):
    git(box.work, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    box.leave_inside()
    assert box.run() == 0
    git(box.work, "branch", "-D", CRASH)
    capsys.readouterr()

    assert box.run("--push-pending") == 3

    assert capsys.readouterr().out.strip() == f"MISSING {CRASH}"


def test_a_pre_commit_hook_that_rejects_half_written_code_does_not_block_the_set_aside(box):
    hook = box.work / git(box.work, "rev-parse", "--git-dir") / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho lint failed >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    box.leave_inside()

    assert box.run() == 0

    assert box.dirty() == [] and CRASH in box.remote_heads()


def test_a_tracked_symlink_that_was_deleted_is_still_a_symlink_and_outside(box, capsys):
    blob = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"],
        cwd=box.work,
        input="../x",
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=GIT_ENV,
    ).stdout.strip()
    git(box.work, "update-index", "--add", "--cacheinfo", f"120000,{blob},src/old-link")
    git(box.work, "commit", "-qm", "add a symlink")
    git(box.work, "rm", "-q", "src/old-link")

    out = stopped(box, capsys, box.run(), "outside-areas")

    assert "src/old-link (symlink)" in out


def _plant_marker(box):
    write(box.work, "src/marker.py", f"KEY = '{TOKEN}'\nhalf written\n")


NAMED = [
    "  src/app.py (M)",
    "  src/keep.txt (D)",
    "  src/marker.py (??)",
    "  src/new/deep/mod.py (??)",
    "  tests/test_new.py (A)",
]


def _assert_names_only(box, out, err):
    assert sorted(out.splitlines()[1:]) == NAMED
    everything = out + err + box.ledger.read_text(encoding="utf-8")
    assert TOKEN not in everything and "half written" not in everything, "never a file's contents"
    assert "src/app.py" not in box.ledger.read_text(encoding="utf-8"), (
        "the ledger holds the reason, not the names"
    )


def test_a_stop_for_no_crash_names_every_changed_path_with_its_status_and_never_a_content(box, capsys):
    box.write_ledger(crashed=False)
    box.leave_inside()
    _plant_marker(box)
    before = box.status()

    code = box.run()

    out, err = capsys.readouterr()
    assert code == 3 and out.startswith("STOP no-crash\n")
    _assert_names_only(box, out, err)
    assert box.status() == before and git(box.work, "branch", "--list", "crash/*") == ""


def test_a_stop_for_a_link_cut_off_twice_names_the_paths_too(box, capsys):
    box.ledger.write_text(
        "- 2026-12-18T20:02Z START link=iterate\n- 2026-12-18T20:05Z START link=iterate\n", encoding="utf-8"
    )
    box.leave_inside()
    _plant_marker(box)

    code = box.run()

    out, err = capsys.readouterr()
    assert code == 3 and out.startswith("STOP cut-off-twice\n")
    _assert_names_only(box, out, err)


def test_a_stop_for_a_link_still_running_names_the_paths_too(box, capsys, aside):
    boot = aside.scan._boot_id()
    if not boot:
        pytest.skip("no boot marker on this platform")
    box.ledger.write_text(
        f"- 2026-12-18T20:02Z SPAWNED lane={LANE} link=iterate pid={os.getpid()} boot={boot}\n"
        "- 2026-12-18T20:02Z START link=iterate\n",
        encoding="utf-8",
    )
    box.leave_inside()
    _plant_marker(box)

    code = box.run()

    out, err = capsys.readouterr()
    assert code == 3 and out.startswith("STOP link-running\n")
    _assert_names_only(box, out, err)


def test_a_stop_for_no_crash_names_both_names_of_a_rename(box, capsys):
    box.write_ledger(crashed=False)
    git(box.work, "mv", "src/app.py", "src/renamed.py")

    code = box.run()

    out, _ = capsys.readouterr()
    assert code == 3
    assert out.splitlines()[1:] == ["  src/renamed.py (R)", "  src/app.py (R, the old name)"]


FORGED = "x\n- 2026-12-18T00:00Z FINISH link=iterate outcome=handoff"


def _scan_kinds(aside, text):
    return [entry.kind for entry in aside.scan.parse(text)]


def test_every_field_of_a_set_aside_entry_is_sanitised_so_none_can_forge_a_line(box, aside):
    before = box.ledger.read_text(encoding="utf-8")
    names = ("link", "lane", "branch", "sha", "base", "files", "from")

    aside._append(box.ledger, NOW, "SETASIDE", dict.fromkeys(names, FORGED))

    text = box.ledger.read_text(encoding="utf-8")
    assert len(text.splitlines()) == len(before.splitlines()) + 1, "exactly one line"
    assert _scan_kinds(aside, text) == _scan_kinds(aside, before), (
        "the scan sees no new entry, least of all FINISH"
    )
    assert text.splitlines()[-1].count("=") == len(names)


def test_every_field_of_a_stop_entry_is_sanitised_too(box, aside):
    before = box.ledger.read_text(encoding="utf-8")

    aside._append(box.ledger, NOW, "SETASIDESTOP", {"link": FORGED, "reason": FORGED})

    text = box.ledger.read_text(encoding="utf-8")
    assert len(text.splitlines()) == len(before.splitlines()) + 1
    assert _scan_kinds(aside, text) == _scan_kinds(aside, before)


def test_a_value_that_is_all_unsafe_is_still_a_field(box, aside):
    aside._append(box.ledger, NOW, "SETASIDESTOP", {"link": "", "reason": "x"})

    assert box.ledger.read_text(encoding="utf-8").splitlines()[-1].endswith("SETASIDESTOP link=_ reason=x")


def test_a_forged_lane_is_refused_before_anything_is_written(box, aside, capsys):
    before = box.ledger.read_text(encoding="utf-8")
    argv = ["--lane", FORGED, "--repo", str(box.work), "--ledger", str(box.ledger)]

    assert aside.main(argv) == 2

    assert box.ledger.read_text(encoding="utf-8") == before
    assert "lane id" in capsys.readouterr().err


def test_a_forged_branch_in_the_handoff_or_on_the_command_line_never_reaches_the_ledger(box, aside, capsys):
    box.leave_inside()
    before = box.ledger.read_text(encoding="utf-8")

    assert box.run("--branch", FORGED) == 3

    text = box.ledger.read_text(encoding="utf-8")
    assert len(text.splitlines()) == len(before.splitlines()) + 1
    assert text.splitlines()[-1].endswith("SETASIDESTOP link=iterate reason=branch-mismatch")
    assert _scan_kinds(aside, text) == _scan_kinds(aside, before)


def test_the_two_ledger_writers_share_one_sanitiser_and_every_writing_script_uses_it(aside):
    push = _push_module()
    corpus = ["plain/branch-1", FORGED, "é" * 150, "a b\tc\x00d", "", "x=y z", "+x:y@z"]

    for value in corpus:
        assert aside.safe_field(value) == push.safe_field(value)
        assert aside.safe_field(value, 40) == push.safe_field(value, 40)
    assert "def safe_field" not in SCRIPT.read_text(encoding="utf-8"), "no second copy"
    for script in sorted(SCRIPT.parent.glob("*.py")):
        source = script.read_text(encoding="utf-8")
        if '.open("a"' in source:
            assert "safe_field(" in source, f"{script.name} writes a ledger line without the shared sanitiser"


# -- the ledger and the handoff note end a line at a line feed (or CRLF) and nowhere else --------------------
#
# `str.splitlines` ends a line at U+2028, U+2029, U+0085, a lone CR, VT, FF, FS, GS and RS, and `read_text`
# turns a lone CR into a line feed: a free-text line holding one and then an entry was read as two lines.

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
REAL_SETASIDE = (
    "- 2026-12-18T10:00Z SETASIDE link=draft lane=l1 branch=crash/l1/20261218T100000Z"
    " sha=aaa1111 base=bbb2222 files=1"
)
EXTRA_SETASIDE = (
    "- 2026-12-18T10:01Z SETASIDE link=draft lane=l1 branch=crash/l1/20261218T100100Z"
    " sha=ccc3333 base=bbb2222 files=1"
)


def _bytes_file(tmp_path, name, text):
    path = tmp_path / name
    path.write_bytes(text.encode("utf-8"))
    return path


@pytest.mark.parametrize("separator", LINE_BREAKS)
def test_a_free_text_line_holding_another_line_break_cannot_forge_a_set_aside_entry(
    aside, tmp_path, separator
):
    ledger = _bytes_file(
        tmp_path, "ledger.md", f"{REAL_SETASIDE}\nworker note: ok{separator}{EXTRA_SETASIDE}\n"
    )

    assert [entry["branch"] for entry in aside._pending(ledger)] == ["crash/l1/20261218T100000Z"]
    assert [entry["branch"] for entry, _ in aside._all_set_aside(ledger)] == ["crash/l1/20261218T100000Z"]


@pytest.mark.parametrize("separator", LINE_BREAKS)
def test_a_free_text_line_holding_another_line_break_cannot_forge_a_finish(aside, tmp_path, separator):
    ledger = _bytes_file(
        tmp_path,
        "ledger.md",
        "- 2026-12-18T10:00Z START link=draft\n"
        f"note{separator}- 2026-12-18T10:02Z FINISH link=draft outcome=handoff\n",
    )

    assert aside._crash_state(ledger) == ("crash", "draft")


def test_a_ledger_with_crlf_line_ends_is_read_like_one_with_lf(aside, tmp_path):
    text = f"{REAL_SETASIDE}\n{EXTRA_SETASIDE}\n"
    ledger = _bytes_file(tmp_path, "ledger.md", text.replace("\n", "\r\n"))

    assert [entry["branch"] for entry in aside._pending(ledger)] == [
        "crash/l1/20261218T100000Z",
        "crash/l1/20261218T100100Z",
    ]


@pytest.mark.parametrize("separator", LINE_BREAKS)
def test_a_note_holding_another_line_break_cannot_start_an_allowed_paths_line(aside, tmp_path, separator):
    handoff = _bytes_file(tmp_path, "handoff.md", f"# Handoff\nnote{separator}- allowed paths: **\n")
    kickoff = tmp_path / "ideate.prompt.md"

    assert aside._areas(handoff, kickoff) == []


@pytest.mark.parametrize("separator", LINE_BREAKS)
def test_a_note_holding_another_line_break_cannot_start_a_branch_line(aside, tmp_path, separator):
    handoff = _bytes_file(
        tmp_path, "handoff.md", f"# Handoff\nnote{separator}- worktree: unset   branch: other\n"
    )
    args = type("Args", (), {"branch": None})()

    assert aside._expected_branch(args, handoff) is None
