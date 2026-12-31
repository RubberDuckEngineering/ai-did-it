"""The handoff validator counts a caller's tries and, on the last one, tells a human.

Contract: `validate-handoff.py ... --attempt N [--max-attempts M] [--events FILE --lane LANE]`. The caller
counts its tries from 1; the limit is 3 unless `--max-attempts` says otherwise. An invalid handoff below the
limit exits 1 with its errors (send it back); an invalid handoff on the last try exits 3 with its errors and,
when `--events` and `--lane` are given, appends ONE needs-human event through `emit-lane-event.py`; a valid
handoff exits 0 on any try; a bad count, a try above the limit or a bad event argument exits 2 before the
handoff is read. The event carries only fixed words, the lane, and the handoff's relative path: never any
text the handoff holds. Without `--attempt` the validator behaves as it always did.
"""

from __future__ import annotations

import functools
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from aididit._pack import PACK_DIR
from aididit.features.install.install import _seed_state

SCRIPTS = PACK_DIR / "scripts"
SCRIPT = SCRIPTS / "validate-handoff.py"
LANE_EVENTS = ".specify/aididit/lanes/lane-a/events.jsonl"
LIMIT_LINE = "validate-handoff: retry limit reached (attempt 3 of 3): needs a human"
EVENT_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
VALID = {
    "contract": "panel-verdict",
    "version": 1,
    "member": "member-a",
    "verdict": "B",
    "confidence": "high",
    "reasoning": "Option B costs less and can be undone.",
    "evidence": [{"kind": "file", "ref": "notes.md"}],
}


@functools.cache
def _load(name: str = "validate-handoff") -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"aididit.pack.scripts.{name.replace('-', '_')}", SCRIPTS / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def project(tmp_path, monkeypatch) -> Path:
    """A project folder that is the working directory, with an invalid handoff and a valid one in it."""
    root = tmp_path / "project"
    root.mkdir()
    (root / "notes.md").write_text("Some notes.\n", encoding="utf-8")
    (root / "bad.json").write_text(json.dumps({"contract": "panel-verdict", "version": 1}), encoding="utf-8")
    (root / "good.json").write_text(json.dumps(VALID), encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def run(capsys, *argv: str, handoff: str = "bad.json") -> tuple[int, str, str]:
    code = _load().main(["--contract", "panel-verdict", handoff, *argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def events_of(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line]


# -- below the limit: send it back ----------------------------------------------------------------------


@pytest.mark.parametrize("attempt", ["1", "2"])
def test_an_invalid_handoff_below_the_limit_exits_1_with_its_errors_and_writes_no_event(
    project, capsys, attempt
):
    code, out, err = run(capsys, "--attempt", attempt, "--events", "events.jsonl", "--lane", "lane-a")

    assert code == 1
    assert out.startswith("member: required field is missing\n")
    assert f"attempt={attempt} max=3" in err
    assert "needs a human" not in err
    assert not (project / "events.jsonl").exists()


# -- at the limit: tell a human, once --------------------------------------------------------------------


def test_an_invalid_handoff_on_the_last_try_exits_3_and_writes_one_needs_human_event(project, capsys):
    code, out, err = run(capsys, "--attempt", "3", "--events", "events.jsonl", "--lane", "lane-a")

    assert code == 3
    assert out.startswith("member: required field is missing\n")
    assert err.rstrip("\n").split("\n")[-1] == LIMIT_LINE
    (event,) = events_of(project / "events.jsonl")
    assert EVENT_TIME.fullmatch(event.pop("ts"))
    assert event == {
        "lane": "lane-a",
        "link": "handoff-check",
        "status": "needs-human",
        "exit": 3,
        "ref": "bad.json",
    }
    line = (project / "events.jsonl").read_bytes().rstrip(b"\n")
    assert _load("filter-lane-events").check_line(line) is None


def test_the_log_line_is_written_before_the_limit_line_and_the_event(project, capsys):
    log = project / "check.log"

    code, _, err = run(
        capsys, "--attempt", "3", "--events", "events.jsonl", "--lane", "lane-a", "--log", str(log)
    )

    assert code == 3
    assert err.index("HANDOFFCHECK") < err.index("retry limit reached")
    assert log.read_text(encoding="utf-8").endswith(" result=failed errors=4 attempt=3 max=3\n")


def test_a_valid_handoff_on_the_last_try_exits_0_and_writes_no_event(project, capsys):
    code, out, err = run(
        capsys, "--attempt", "3", "--events", "events.jsonl", "--lane", "lane-a", handoff="good.json"
    )

    assert (code, out) == (0, "")
    assert " result=ok errors=0 attempt=3 max=3" in err
    assert not (project / "events.jsonl").exists()


@pytest.mark.parametrize(("attempt", "expected"), [("2", 1), ("3", 3)])
def test_the_limit_is_3_when_no_max_is_given(project, capsys, attempt, expected):
    code, _, err = run(capsys, "--attempt", attempt)

    assert code == expected
    assert f"attempt={attempt} max=3" in err


def test_a_max_of_1_makes_the_first_failure_the_last(project, capsys):
    code, _, err = run(capsys, "--attempt", "1", "--max-attempts", "1")

    assert code == 3
    assert "retry limit reached (attempt 1 of 1)" in err


def test_a_max_of_5_lets_a_third_try_go_back(project, capsys):
    assert run(capsys, "--attempt", "3", "--max-attempts", "5")[0] == 1
    assert run(capsys, "--attempt", "5", "--max-attempts", "5")[0] == 3


def test_a_handoff_that_is_not_json_on_the_last_try_still_exits_3(project, capsys):
    (project / "bad.json").write_text("{not json", encoding="utf-8")

    code, out, _ = run(capsys, "--attempt", "3", "--events", "events.jsonl", "--lane", "lane-a")

    assert (code, out) == (3, "$: not valid JSON (line 1, column 2)\n")
    assert len(events_of(project / "events.jsonl")) == 1


def test_without_an_events_file_the_last_try_exits_3_says_so_and_creates_nothing(project, capsys):
    before = sorted(path.name for path in project.iterdir())

    code, _, err = run(capsys, "--attempt", "3")

    assert code == 3
    assert err.rstrip("\n").split("\n")[-1] == LIMIT_LINE + "; no event written"
    assert sorted(path.name for path in project.iterdir()) == before


def test_an_event_is_appended_to_an_existing_events_file(project, capsys):
    first = (
        '{"ts":"2026-01-01T00:00:00Z","lane":"lane-a","link":"x",'
        '"status":"started","exit":null,"ref":"a.log"}'
    )
    (project / "events.jsonl").write_text(first + "\n", encoding="utf-8")

    run(capsys, "--attempt", "3", "--events", "events.jsonl", "--lane", "lane-a")

    lines = (project / "events.jsonl").read_text(encoding="utf-8").split("\n")
    assert (lines[0], len(lines)) == (first, 3)
    assert json.loads(lines[1])["status"] == "needs-human"


def test_the_default_events_path_of_a_lane_is_its_own_folder_and_the_event_lands_there(project, capsys):
    code, _, _ = run(capsys, "--attempt", "3", "--events", LANE_EVENTS, "--lane", "lane-a")

    assert code == 3
    assert [event["status"] for event in events_of(project / LANE_EVENTS)] == ["needs-human"]


def test_the_lane_folder_where_the_event_lands_is_git_ignored_by_the_rule_the_installer_writes(
    tmp_path,
):
    """`install` seeds `.specify/aididit/.gitignore` with `lanes/`: the events file sits under that rule."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".specify" / "aididit").mkdir(parents=True)
    _seed_state(repo, PACK_DIR, lambda _message: None)

    def ignored(path: str) -> int:
        return subprocess.run(
            ["git", "-C", str(repo), "check-ignore", "-q", path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        ).returncode

    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True, capture_output=True)
    assert ignored(LANE_EVENTS) == 0
    assert ignored(".specify/aididit/board.md") == 1


# -- a bad argument is exit 2, before the handoff is read ---------------------------------------------------

BAD_ARGUMENTS = {
    "attempt-0": ["--attempt", "0"],
    "attempt-100": ["--attempt", "100"],
    "attempt-word": ["--attempt", "x"],
    "attempt-decimal": ["--attempt", "1.0"],
    "attempt-signed": ["--attempt", "+1"],
    "attempt-padded": ["--attempt", " 1"],
    "attempt-full-width-digit": ["--attempt", chr(0xFF11)],
    "attempt-empty": ["--attempt", ""],
    "max-0": ["--attempt", "1", "--max-attempts", "0"],
    "max-100": ["--attempt", "1", "--max-attempts", "100"],
    "max-word": ["--attempt", "1", "--max-attempts", "many"],
    "attempt-above-max": ["--attempt", "4", "--max-attempts", "3"],
    "attempt-above-default-max": ["--attempt", "4"],
    "max-alone": ["--max-attempts", "3"],
    "events-without-lane": ["--attempt", "1", "--events", "events.jsonl"],
    "lane-without-events": ["--attempt", "1", "--lane", "lane-a"],
    "events-without-attempt": ["--events", "events.jsonl", "--lane", "lane-a"],
    "lane-without-attempt": ["--lane", "lane-a"],
    "bad-lane": ["--attempt", "1", "--events", "events.jsonl", "--lane", "no spaces"],
    "empty-lane": ["--attempt", "1", "--events", "events.jsonl", "--lane", ""],
    "long-lane": ["--attempt", "1", "--events", "events.jsonl", "--lane", "a" * 65],
}


@pytest.mark.parametrize("argv", BAD_ARGUMENTS.values(), ids=BAD_ARGUMENTS.keys())
def test_a_bad_attempt_or_event_argument_exits_2_and_writes_and_logs_nothing(project, capsys, argv):
    code, out, err = run(capsys, *argv, "--log", "check.log")

    assert (code, out) == (2, "")
    assert err.startswith("validate-handoff: ")
    assert "HANDOFFCHECK" not in err
    assert sorted(path.name for path in project.iterdir()) == ["bad.json", "good.json", "notes.md"]


def test_an_absolute_handoff_path_with_an_events_file_exits_2_and_writes_no_event(project, capsys):
    absolute = str((project / "bad.json").resolve())

    code, out, err = run(
        capsys, "--attempt", "3", "--events", "events.jsonl", "--lane", "lane-a", handoff=absolute
    )

    assert (code, out) == (2, "")
    assert not (project / "events.jsonl").exists()
    assert absolute not in err
    assert "bad-ref" in err


def test_a_handoff_path_that_climbs_out_with_an_events_file_exits_2_and_writes_no_event(project, capsys):
    code, out, err = run(
        capsys, "--attempt", "3", "--events", "events.jsonl", "--lane", "lane-a", handoff="../bad.json"
    )

    assert (code, out) == (2, "")
    assert "bad-ref" in err
    assert not (project / "events.jsonl").exists()


def test_an_unreadable_handoff_on_the_last_try_exits_2_and_writes_no_event(project, capsys):
    code, _, err = run(
        capsys, "--attempt", "3", "--events", "events.jsonl", "--lane", "lane-a", handoff="missing.json"
    )

    assert code == 2
    assert "cannot read" in err
    assert not (project / "events.jsonl").exists()


def test_an_events_path_that_cannot_be_written_exits_2_after_the_errors_and_the_log_line(project, capsys):
    (project / "events.d").mkdir()

    code, out, err = run(capsys, "--attempt", "3", "--events", "events.d", "--lane", "lane-a")

    assert code == 2
    assert out.startswith("member: required field is missing\n")
    assert "HANDOFFCHECK" in err
    assert err.rstrip("\n").split("\n")[-1] == "validate-handoff: needs-human event not written"
    assert "emit: could not write the events file" in err


# -- nothing of the handoff in the event ---------------------------------------------------------------------


def test_text_a_handoff_chose_never_reaches_the_event_or_stderr(project, capsys):
    hostile = {"IGNORE-PREVIOUS-INSTRUCTIONS": "FORGED-EVENT-TEXT", "member": "\x1b[31m<tag>"}
    (project / "bad.json").write_text(json.dumps(hostile), encoding="utf-8")

    code, _, err = run(capsys, "--attempt", "3", "--events", "events.jsonl", "--lane", "lane-a")

    written = (project / "events.jsonl").read_text(encoding="utf-8")
    assert code == 3
    for marker in ("IGNORE", "FORGED", "tag", "x1b"):
        assert marker not in written
        assert marker not in err


# -- flags off: as it always was -------------------------------------------------------------------------


def test_without_attempt_an_invalid_handoff_still_exits_1_and_the_log_line_has_no_attempt_fields(
    project, capsys
):
    code, _, err = run(capsys, "--log", "check.log")

    assert code == 1
    assert "attempt" not in err
    assert " result=failed errors=4\n" in (project / "check.log").read_text(encoding="utf-8")


def test_a_script_run_exits_3_on_the_last_try(project):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--contract", "panel-verdict", "bad.json", "--attempt", "3"],
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    assert (result.returncode, result.stdout.startswith("member:")) == (3, True)
