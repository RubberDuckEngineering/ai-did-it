"""Feature: a git call of rebuild-lanes.py that does not answer never crashes the run.

Every git call of the script passes a timeout, and only `git fetch` was caught when it ran out: any other call
raised `subprocess.TimeoutExpired` out of `main` and ended the run with a traceback, half way through a list.
Now each call is one wrapper's, and a timeout is a reported step.

Acceptance criteria
- Given a call the run needs before it can list anything (the repository check, the default branch
  check, the branch listing) times out, when the script runs, then it prints
  `STOP git-timeout call=<subcommand>`, exits 3 like an unreachable remote, writes nothing and prints
  no traceback.
- Given a call for one branch (its diff, its tasks file, its commit) times out, when the script
  runs, then that branch is reported `SKIPPED <branch> call=<subcommand> [lane=<id>]
  reason=git-timeout` and left alone, every other branch is still listed and rebuilt, and the exit
  code is 1 (a branch waits for a person).
- The branch and the lane id are shown through the script's escape; the call is a fixed word, never
  an argument.

These rows use real git and a bare remote, with a runner that raises the timeout for the one call in turn.
"""

from __future__ import annotations

import importlib.util
import subprocess

import pytest

from aididit._pack import PACK_DIR
from tests.pack.test_rebuild_lanes import GIT_ENV, World, _branch_or_skip

SCRIPT = PACK_DIR / "scripts/rebuild-lanes.py"
LANE_BRANCH = "AID-4-rebuild"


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


@pytest.fixture
def drilled(tmp_path):
    world = World(tmp_path)
    world.drill()
    world.clone()
    return world


def stalled_when(match, calls=None):
    """A runner that raises the timeout for each git call `match(argv)` accepts, and runs the rest."""

    def runner(argv, *args, **kwargs):
        if calls is not None:
            calls.append(list(argv))
        if match(list(argv)):
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return subprocess.run(argv, *args, **kwargs)

    return runner


def about(branch):
    return lambda argv: any(branch in part for part in argv)


def out_err(capsys):
    captured = capsys.readouterr()
    return captured.out.split("\n")[:-1], captured.err


REST = [
    "HAS-PR AID-9-finished item=AID-9 pr=#12 state=merged",
    "CRASH crash/aid-4/20261218T201530Z",
    "UNPLACED stray-experiment reason=no-tasks",
]
READ = "READ prs=prs.json count=1 limit=500 truncated=no"

# -- a call the run needs before it can list anything ----------------------------------------------------

BEFORE_LISTING = [
    pytest.param(lambda argv: "--git-dir" in argv, "rev-parse", [], id="repository-check"),
    pytest.param(lambda argv: "--verify" in argv, "rev-parse", [], id="default-branch-check"),
    # the READ line, which names the PR file, is printed before the branches are asked for
    pytest.param(lambda argv: "for-each-ref" in argv, "for-each-ref", [READ], id="branch-listing"),
]


@pytest.mark.parametrize(("match", "call", "before"), BEFORE_LISTING)
def test_a_call_needed_before_the_listing_that_times_out_is_a_clean_stop(
    drilled, rebuild, capsys, match, call, before
):
    assert drilled.run(rebuild, "--rebuild", runner=stalled_when(match)) == 3

    out, err = out_err(capsys)
    assert out == [*before, f"STOP git-timeout call={call}"]
    assert err == ""
    assert not drilled.lanes.exists()


def test_a_run_where_every_call_times_out_is_a_clean_stop_at_the_first(drilled, rebuild, capsys):
    calls = []

    assert drilled.run(rebuild, "--rebuild", runner=stalled_when(lambda argv: True, calls)) == 3

    out, err = out_err(capsys)
    assert out == ["STOP git-timeout call=rev-parse"]
    assert err == "" and len(calls) == 1 and not drilled.lanes.exists()


# -- a call for one branch ----------------------------------------------------------------------------------

PER_BRANCH = [
    pytest.param(
        lambda argv: "diff" in argv and any(f"origin/{LANE_BRANCH}" in part for part in argv),
        f"SKIPPED {LANE_BRANCH} call=diff reason=git-timeout",
        id="diff",
    ),
    pytest.param(
        lambda argv: "show" in argv and any(f"origin/{LANE_BRANCH}:" in part for part in argv),
        f"SKIPPED {LANE_BRANCH} call=show lane=aid-4 reason=git-timeout",
        id="show",
    ),
    pytest.param(
        lambda argv: "--short=7" in argv and about(f"refs/remotes/origin/{LANE_BRANCH}")(argv),
        f"SKIPPED {LANE_BRANCH} call=rev-parse lane=aid-4 reason=git-timeout",
        id="commit",
    ),
]


@pytest.mark.parametrize(("match", "skipped"), PER_BRANCH)
@pytest.mark.parametrize("rebuild_flag", [[], ["--rebuild"]], ids=["listing", "rebuild"])
def test_a_branch_whose_call_times_out_is_skipped_and_the_others_still_complete(
    drilled, rebuild, capsys, match, skipped, rebuild_flag
):
    assert drilled.run(rebuild, *rebuild_flag, runner=stalled_when(match)) == 1

    out, err = out_err(capsys)
    assert out == [READ, skipped, *REST]
    assert err == ""
    assert not drilled.lanes.exists(), "the skipped lane is not rebuilt, and nothing else was"


def test_every_branch_call_timing_out_skips_every_branch_and_still_exits_1(drilled, rebuild, capsys):
    def match(argv):
        return "diff" in argv or "show" in argv or "--short=7" in argv

    assert drilled.run(rebuild, "--rebuild", runner=stalled_when(match)) == 1

    out, err = out_err(capsys)
    assert out[0] == READ
    assert [line.split(" ")[:2] for line in out[1:]] == [
        ["SKIPPED", LANE_BRANCH],
        ["SKIPPED", "AID-9-finished"],
        ["SKIPPED", "crash/aid-4/20261218T201530Z"],
        ["SKIPPED", "stray-experiment"],
    ]
    assert err == "" and not drilled.lanes.exists()


def test_the_other_lane_is_rebuilt_when_one_lane_times_out(tmp_path, rebuild, capsys):
    world = World(tmp_path)
    world.drill()
    world.lane_branch("AID-7-second", 1, "specs/003-second")
    world.items.write_text("AID-4\tIn Progress\nAID-7\tIn Progress\nAID-9\tIn Review\n", encoding="utf-8")
    world.clone()

    def match(argv):
        return "diff" in argv and about(f"origin/{LANE_BRANCH}")(argv)

    assert world.run(rebuild, "--rebuild", runner=stalled_when(match)) == 1

    out, err = out_err(capsys)
    assert f"SKIPPED {LANE_BRANCH} call=diff reason=git-timeout" in out
    assert any(line.startswith("REBUILT AID-7-second lane=aid-7") for line in out)
    assert [path.name for path in world.lanes.iterdir()] == ["aid-7"]
    assert err == ""


def test_a_branch_name_that_hides_something_is_shown_escaped_in_the_skipped_line(tmp_path, rebuild, capsys):
    world = World(tmp_path)
    name = "AID-4-" + chr(0x202E) + "x"
    _branch_or_skip(world, name)
    world.items.write_text("AID-4\tIn Progress\n", encoding="utf-8")

    assert world.run(rebuild, runner=stalled_when(lambda argv: "diff" in argv)) == 1

    out, err = out_err(capsys)
    assert "SKIPPED AID-4-\\u202ex call=diff reason=git-timeout" in out
    assert chr(0x202E) not in "".join(out) + err


def test_the_call_named_is_always_a_git_subcommand_from_the_fixed_list(drilled, rebuild, capsys):
    calls = []

    drilled.run(rebuild, "--rebuild", runner=stalled_when(lambda argv: False, calls))

    capsys.readouterr()
    assert {argv[1] for argv in calls} <= set(rebuild.GIT_CALLS)
    assert set(rebuild.GIT_CALLS) == {argv[1] for argv in calls}


def test_the_exit_codes_say_what_a_timeout_does(rebuild):
    assert "did not answer" in rebuild.EXIT_MEANINGS[3]
    assert "timed out" in rebuild.EXIT_MEANINGS[1]
