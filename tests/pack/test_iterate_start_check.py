"""Feature: Iterate looks at the tree before it does anything else, and never carries leftovers into a task.

Iterate run directly (not through Assemble's resume check) used to start on a tree with uncommitted changes
and carry them into the next task commit without telling anyone. Step 0, item 6, now runs
`set-aside.py` first. These tests run the documented start with the real scripts, real git and a bare
repository standing in for the remote: the check, then Iterate's own START entry, then the start push.
Iterate itself is a prompt, so the steps it documents are driven here in the order it documents them.

Acceptance criteria
- Given a dirty tree and a crash on record, when Iterate starts, then the leftovers are set aside, the start
  is clean, and no commit that reaches the remote through the lane branch holds them. (drill a)
- Given a dirty tree and no crash on record, when Iterate starts, then it stops and names the paths, writes
  no START, pushes nothing and moves nothing. (drill b)
- Given a clean tree, when Iterate starts, then the check says CLEAN and changes nothing. (drill c)
- Given a dirty tree with a planted secret and a crash on record, when Iterate starts, then nothing is
  pushed and it stops. (drill d)
- Given leftovers were set aside and Iterate then wrote its START, when that same run crashes again, then
  the scan reads cut-off 2 and asks.
"""

from __future__ import annotations

from aididit._pack import PACK_DIR
from tests.pack.test_set_aside_drill import BRANCH, LANE, SCANNER, TOKEN, git, program, two_tasks_done

SCAN = str(PACK_DIR / "scripts/resume-scan.py")
LEFTOVERS = ["src/feature.py", "tests/test_feature.py"]


def start_iterate(drill, now="2026-12-18T22:00Z"):
    """Step 0, item 6, then the START entry, then the start push: the order Iterate documents."""
    check = drill.set_aside("--branch", BRANCH, "--board", ".specify/aididit/board.md")
    outcome = {"check": check, "started": False, "pushed": None}
    if check.returncode != 0:
        return outcome
    with drill.ledger.open("a", encoding="utf-8") as handle:
        handle.write(f"- {now} START link=iterate\n")
    outcome["started"] = True
    outcome["pushed"] = drill.push()
    return outcome


def starts(drill):
    return drill.ledger.read_text(encoding="utf-8").count(" START link=iterate")


def unpushed_commit(drill):
    """Draft's work, committed and not yet pushed: what the start push exists to save."""
    (drill.work / "specs/001-drill/plan.md").write_text("plan\n", encoding="utf-8")
    git(drill.work, "add", "specs/001-drill/plan.md")
    git(drill.work, "commit", "-q", "-m", "docs(spec): plan the drill story")
    return git(drill.work, "rev-parse", BRANCH)


def test_a_dirty_tree_after_a_crash_is_set_aside_and_iterate_starts_clean(tmp_path):
    drill = two_tasks_done(tmp_path)
    draft = unpushed_commit(drill)
    drill.crash_mid_task(LEFTOVERS)

    outcome = start_iterate(drill)

    assert outcome["check"].returncode == 0, outcome["check"].stdout + outcome["check"].stderr
    assert outcome["check"].stdout.startswith("SETASIDE branch=crash/")
    assert outcome["started"] and outcome["pushed"].returncode == 0
    assert drill.dirty() == [] and git(drill.work, "branch", "--show-current") == BRANCH
    assert drill.remote_heads()[BRANCH] == draft, "the start push saved Draft's work"
    [crash] = drill.crash_branches()
    assert crash in drill.remote_heads()

    drill.ran.clear()
    drill.do_task(3)
    drill.do_task(4)
    touched = git(drill.work, "log", "--name-only", "--format=", f"origin/main..{BRANCH}")
    assert "feature.py" not in touched and "test_feature.py" not in touched, (
        "no leftover reached a task commit"
    )
    assert "feature.py" not in git(drill.work, "ls-tree", "-r", "--name-only", f"origin/{BRANCH}")
    assert drill.ran == ["T003", "T004"]


def test_the_ledger_order_is_check_then_start_and_a_second_crash_of_the_same_run_asks(tmp_path):
    drill = two_tasks_done(tmp_path)
    drill.crash_mid_task(LEFTOVERS)

    assert start_iterate(drill)["started"]

    kinds = [
        line.split()[2]
        for line in drill.ledger.read_text(encoding="utf-8").splitlines()
        if line.startswith("- ")
    ]
    new_start = max(index for index, kind in enumerate(kinds) if kind == "START")
    assert kinds.index("SETASIDE") < new_start, "the set-aside comes before the new START"
    assert kinds[new_start:] == ["START", "PUSHED"], "then the start push, and nothing before it"
    lanes_dir = str(drill.lane_dir.parent)
    scan = program(SCAN, "--lanes-dir", lanes_dir)
    assert scan.returncode == 1 and scan.stdout.strip() == f"ASK {LANE} iterate cut-off=2"

    drill.crash_mid_task(["src/second.py"])
    again = drill.set_aside("--branch", BRANCH)
    assert again.returncode == 3 and again.stdout.startswith("STOP cut-off-twice\n")
    assert "  src/second.py (??)" in again.stdout


def test_a_dirty_tree_with_no_crash_on_record_stops_names_the_paths_and_moves_nothing(tmp_path):
    drill = two_tasks_done(tmp_path)
    drill.ledger.write_text(
        "- 2026-12-18T20:00Z START link=iterate\n- 2026-12-18T20:30Z FINISH link=iterate outcome=handoff\n",
        encoding="utf-8",
    )
    draft = unpushed_commit(drill)
    drill.crash_mid_task(["src/feature.py", "docs/notes.md"])
    before, ledger_before = drill.status(), starts(drill)
    heads = drill.remote_heads()

    outcome = start_iterate(drill)

    check = outcome["check"]
    assert check.returncode == 3 and check.stdout.startswith("STOP no-crash\n")
    assert "  src/feature.py (??)" in check.stdout and "  docs/notes.md (??)" in check.stdout
    assert not outcome["started"] and starts(drill) == ledger_before, "a stop writes no START"
    assert drill.status() == before and drill.crash_branches() == []
    assert drill.remote_heads() == heads and heads[BRANCH] != draft, "nothing was pushed"


def test_a_clean_tree_changes_nothing_from_today(tmp_path):
    drill = two_tasks_done(tmp_path)
    draft = unpushed_commit(drill)
    ledger_before = drill.ledger.read_text(encoding="utf-8")

    check = drill.set_aside("--branch", BRANCH, "--board", ".specify/aididit/board.md")

    assert check.returncode == 0 and check.stdout == "CLEAN\n" and check.stderr == ""
    assert drill.ledger.read_text(encoding="utf-8") == ledger_before, "the check wrote nothing"
    outcome = start_iterate(drill)
    assert outcome["started"] and outcome["pushed"].returncode == 0
    assert drill.remote_heads()[BRANCH] == draft and drill.crash_branches() == []


def test_a_planted_secret_in_the_leftovers_after_a_crash_stops_iterate_and_pushes_nothing(tmp_path):
    drill = two_tasks_done(tmp_path, gate=(SCANNER,))
    draft = unpushed_commit(drill)
    drill.crash_mid_task(["src/feature.py"])
    (drill.work / "src/feature.py").write_text(f"KEY = '{TOKEN}'\n", encoding="utf-8")
    heads = drill.remote_heads()

    outcome = start_iterate(drill)

    check = outcome["check"]
    assert check.returncode == 4, check.stdout + check.stderr
    assert not outcome["started"] and outcome["pushed"] is None
    assert TOKEN not in check.stdout + check.stderr + drill.ledger.read_text(encoding="utf-8")
    assert drill.remote_heads() == heads and heads[BRANCH] != draft, (
        "neither the crash branch nor Draft's work"
    )
    [crash] = drill.crash_branches()
    assert TOKEN in git(drill.work, "show", f"{crash}:src/feature.py")
    assert drill.dirty() == []
