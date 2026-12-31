"""The incident recorder (`scripts/record-incident.py`) appends one line per incident to a log.

Contract: `record-incident.py --log <file> --lane-dir <dir> --lane L --model M --link K --layer Y --rule R
--severity S --evidence E [--time T]` validates every field against a fixed ASCII pattern and appends one
line, `- <time> INCIDENT lane=.. model=.. link=.. layer=.. rule=.. severity=.. evidence=..`, each value
passed through the shared `safe_field`. A field that breaks its rule, a log inside the lane folder, or a
log that cannot be written exits 2 with one fixed line and writes nothing; no input text is ever echoed. A
`critical` record prints one fixed line on stdout, `warning` and `info` print nothing. The log is only
ever appended to.
"""

from __future__ import annotations

import functools
import importlib.util
import io
import os
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from aididit._pack import PACK_DIR

SCRIPT = PACK_DIR / "scripts" / "record-incident.py"
MARKER = "QZXLEAKPROBE"
TIME = "2026-12-29T20:00:00Z"
FIELDS = ("time", "lane", "model", "link", "layer", "rule", "severity", "evidence")
NAME_FIELDS = ("lane", "model", "link", "layer", "rule")
NAME_RULE = "must be 1 to 64 characters of A-Z a-z 0-9 . _ -"
RULES = {
    "time": "must be a UTC time, YYYY-MM-DDTHH:MM:SSZ",
    "severity": "must be critical, warning or info",
    "evidence": "must be none or a relative path of A-Z a-z 0-9 . _ / - (at most 200 characters, "
    "no leading / or -, no empty, . or .. part)",
    **dict.fromkeys(NAME_FIELDS, NAME_RULE),
}
VALID = {
    "time": TIME,
    "lane": "lane-a",
    "model": "model-a",
    "link": "draft",
    "layer": "layer-a",
    "rule": "rule-a",
    "severity": "warning",
    "evidence": "logs/x.log",
}
VALID_LINE = (
    f"- {TIME} INCIDENT lane=lane-a model=model-a link=draft layer=layer-a rule=rule-a "
    "severity=warning evidence=logs/x.log\n"
)


def arabic_indic(text: str) -> str:
    return "".join(
        chr(0x0660 + int(character)) if character in "0123456789" else character for character in text
    )


def fullwidth(text: str) -> str:
    return "".join(
        chr(0xFF01 + ord(character) - 0x21) if "!" <= character <= "~" else character for character in text
    )


@functools.cache
def _load() -> ModuleType:
    """Load the hyphenated script under the package's namespace: coverage matches `aididit` by module name."""
    spec = importlib.util.spec_from_file_location("aididit.pack.scripts.record_incident", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def paths(tmp_path: Path) -> tuple[Path, Path]:
    """(the incident log, the lane folder): the log is a sibling folder of the lanes, never inside one."""
    return tmp_path / "incidents" / "incidents.log", tmp_path / "lanes" / "lane-a"


def argv(log: Path, lane_dir: Path, **changes: str | None) -> list[str]:
    """The command line for a valid record with `changes` applied; None drops the option."""
    values = {**VALID, **changes}
    return [
        "--log",
        str(log),
        "--lane-dir",
        str(lane_dir),
        *[f"--{name}={values[name]}" for name in FIELDS if values[name] is not None],
    ]


def run(arguments: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = _load().main(arguments, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


# -- a valid record --------------------------------------------------------------------------------------


def test_a_valid_record_appends_exactly_one_line(paths):
    log, lane_dir = paths

    code, out, err = run(argv(log, lane_dir))

    assert (code, out, err) == (0, "", "")
    assert log.read_text(encoding="utf-8") == VALID_LINE


def test_the_log_folder_is_created_when_it_is_missing(paths):
    log, lane_dir = paths
    deep = log.parent / "a" / "b" / "incidents.log"

    assert run(argv(deep, lane_dir))[0] == 0
    assert deep.read_text(encoding="utf-8") == VALID_LINE


def test_the_time_defaults_to_now_in_utc(paths):
    log, lane_dir = paths

    assert run(argv(log, lane_dir, time=None))[0] == 0

    assert re.fullmatch(
        r"- [0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z INCIDENT lane=lane-a .*\n",
        log.read_text(encoding="utf-8"),
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"lane": "L" * 64},
        {"lane": "a.b_c-d"},
        {"model": "m"},
        {"link": "Investigate.v2"},
        {"layer": "stream"},
        {"rule": "0"},
        {"severity": "critical"},
        {"severity": "info"},
        {"evidence": "none"},
        {"evidence": "a" * 200},
        {"evidence": "a/b/c.d-e_f"},
        {"evidence": ".specify/aididit/evidence/x.txt"},
        {"time": "2024-02-29T23:59:59Z"},
    ],
    ids=lambda changes: "-".join(f"{key}={value}"[:30] for key, value in changes.items()),
)
def test_each_valid_value_is_recorded(paths, changes):
    log, lane_dir = paths

    assert run(argv(log, lane_dir, **changes))[0] == 0
    assert log.exists()


# -- every field has a rule, and an invalid one writes nothing ---------------------------------------------

BAD_NAMES = [
    "",
    "a" * 65,
    "a b",
    "a\nb",
    "a\rb",
    "a\tb",
    "a\x00b",
    "a=b",
    "a;b",
    "a/b",
    "a" + chr(0xE9),
    "lane-" + arabic_indic("2"),
    fullwidth("lane"),
]
BAD = {
    **{field: BAD_NAMES for field in NAME_FIELDS},
    "time": [
        "",
        "2026-12-29 20:00:00",
        "2026-12-29T20:00:00",
        "2026-12-29T20:00:00Z ",
        "2026-02-30T20:00:00Z",
        "2026-13-01T20:00:00Z",
        "2026-12-29T24:00:00Z",
        arabic_indic("2026") + "-12-29T20:00:00Z",
        fullwidth("2026") + "-12-29T20:00:00Z",
        arabic_indic("2026-12-29T20:00:00Z"),
        fullwidth("2026-12-29T20:00:00Z"),
        "2026-12-29T20:00:00Z\n",
    ],
    "severity": [
        "",
        "CRITICAL",
        "Warning",
        "INFO",
        "high",
        "critical ",
        "critical\n",
        "warning" + chr(0x2028),
        fullwidth("info"),
    ],
    "evidence": [
        "",
        "../x",
        "a/../x",
        "a/./x",
        "/etc/x",
        "-x",
        "a//b",
        "a/",
        "x" * 201,
        "a b",
        "a\nb",
        "C:/x",
        "a\\b",
        "logs/" + arabic_indic("2") + ".log",
        "logs/" + fullwidth("x") + ".log",
        "a\x00b",
    ],
}
BAD_ROWS = [(field, value) for field in FIELDS for value in BAD[field]]


@pytest.mark.parametrize(
    ("field", "value"), BAD_ROWS, ids=[f"{field}-{index}" for index, (field, _) in enumerate(BAD_ROWS)]
)
def test_an_invalid_field_exits_2_with_its_fixed_line_and_writes_nothing(paths, field, value):
    log, lane_dir = paths

    code, out, err = run(argv(log, lane_dir, **{field: value}))

    assert (code, out) == (2, "")
    assert err == f"incident: invalid {field}: {RULES[field]}\n"
    assert not log.exists()
    assert not log.parent.exists()


def test_the_first_invalid_field_in_order_is_the_one_named(paths):
    log, lane_dir = paths

    code, _, err = run(argv(log, lane_dir, severity="bad", lane="a b", evidence="../x"))

    assert (code, err) == (2, f"incident: invalid lane: {RULES['lane']}\n")


# -- nothing of an invalid input is ever echoed ------------------------------------------------------------


@pytest.mark.parametrize("field", FIELDS)
def test_the_text_of_an_invalid_field_is_never_printed_or_logged(paths, field):
    log, lane_dir = paths

    code, out, err = run(argv(log, lane_dir, **{field: f"bad {MARKER}"}))

    assert code == 2
    assert MARKER not in out + err
    assert "QZX" not in out + err
    assert not log.exists()


def test_an_unknown_argument_is_a_usage_error_that_echoes_nothing(paths, capsys):
    log, lane_dir = paths

    with pytest.raises(SystemExit) as stop:
        _load().main([*argv(log, lane_dir), f"--{MARKER}", MARKER])

    captured = capsys.readouterr()
    assert stop.value.code == 2
    assert captured.err.splitlines()[-1] == "incident: bad arguments"
    assert "usage: record-incident.py" in captured.err
    assert MARKER not in captured.out + captured.err
    assert not log.exists()


@pytest.mark.parametrize("field", FIELDS[1:])
def test_a_missing_required_option_is_a_usage_error_and_writes_nothing(paths, capsys, field):
    log, lane_dir = paths

    with pytest.raises(SystemExit) as stop:
        _load().main(argv(log, lane_dir, **{field: None}))

    assert stop.value.code == 2
    assert capsys.readouterr().err.splitlines()[-1] == "incident: bad arguments"
    assert not log.exists()


# -- the log lives outside the lane folder ------------------------------------------------------------------


def _refused(log: Path, lane_dir: Path) -> None:
    code, out, err = run(argv(log, lane_dir))

    assert (code, out, err) == (2, "", "incident: log is inside the lane folder\n")
    assert not log.exists()


def test_a_log_inside_the_lane_folder_is_refused_and_nothing_is_created(paths):
    _, lane_dir = paths

    _refused(lane_dir / "incidents.log", lane_dir)
    _refused(lane_dir / "sub" / "deeper" / "incidents.log", lane_dir)
    assert not lane_dir.exists()


def test_a_log_that_climbs_back_into_the_lane_folder_is_refused(paths):
    _, lane_dir = paths

    _refused(lane_dir / ".." / lane_dir.name / "incidents.log", lane_dir)
    _refused(lane_dir.parent / "elsewhere" / ".." / lane_dir.name / "incidents.log", lane_dir)


def test_a_log_reached_through_a_link_into_the_lane_folder_is_refused(paths, tmp_path):
    _, lane_dir = paths
    lane_dir.mkdir(parents=True)
    alias = tmp_path / "alias"
    try:
        os.symlink(lane_dir, alias, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create symbolic links")

    _refused(alias / "incidents.log", lane_dir)


def test_a_log_beside_or_above_the_lane_folder_is_allowed(paths):
    _, lane_dir = paths
    sibling = lane_dir.parent / (lane_dir.name + "-2") / "incidents.log"
    above = lane_dir.parent / "incidents.log"

    assert run(argv(sibling, lane_dir))[0] == 0
    assert run(argv(above, lane_dir))[0] == 0
    assert sibling.exists()
    assert above.exists()


# -- append only --------------------------------------------------------------------------------------------


def test_a_second_record_is_appended_and_the_first_line_is_untouched(paths):
    log, lane_dir = paths
    run(argv(log, lane_dir))
    first = log.read_bytes()

    run(argv(log, lane_dir, severity="info", rule="rule-b"))

    lines = log.read_bytes().splitlines(keepends=True)
    assert len(lines) == 2
    assert lines[0] == first
    assert (
        lines[1]
        == VALID_LINE.replace("severity=warning", "severity=info").replace("rule-a", "rule-b").encode()
    )


def test_an_existing_log_keeps_its_content(paths):
    log, lane_dir = paths
    log.parent.mkdir(parents=True)
    log.write_text("- earlier line\n", encoding="utf-8")

    run(argv(log, lane_dir))

    assert log.read_text(encoding="utf-8") == "- earlier line\n" + VALID_LINE


def test_the_line_ending_is_a_line_feed(paths):
    log, lane_dir = paths

    run(argv(log, lane_dir))

    assert log.read_bytes() == VALID_LINE.encode()


def test_a_log_that_is_a_folder_exits_2_with_a_fixed_line(paths):
    log, lane_dir = paths
    log.mkdir(parents=True)

    assert run(argv(log, lane_dir)) == (2, "", "incident: could not write the log\n")


def test_a_log_under_a_file_exits_2_with_a_fixed_line(paths):
    log, lane_dir = paths
    log.parent.parent.mkdir(parents=True, exist_ok=True)
    log.parent.write_text("not a folder", encoding="utf-8")

    assert run(argv(log, lane_dir)) == (2, "", "incident: could not write the log\n")


# -- the critical line --------------------------------------------------------------------------------------


def test_a_critical_record_prints_one_fixed_line_and_no_field_content(paths):
    log, lane_dir = paths

    code, out, err = run(argv(log, lane_dir, severity="critical", evidence="logs/secret-name.log"))

    assert (code, out, err) == (0, "incident: CRITICAL recorded\n", "")


@pytest.mark.parametrize("severity", ["warning", "info"])
def test_a_warning_or_info_record_prints_nothing(paths, severity):
    log, lane_dir = paths

    assert run(argv(log, lane_dir, severity=severity)) == (0, "", "")


def test_each_critical_record_prints_its_line_once(paths):
    log, lane_dir = paths

    first = run(argv(log, lane_dir, severity="critical"))
    second = run(argv(log, lane_dir, severity="critical"))

    assert first[1] == second[1] == "incident: CRITICAL recorded\n"
    assert len(log.read_text(encoding="utf-8").splitlines()) == 2


# -- the writer ---------------------------------------------------------------------------------------------


def test_every_value_in_the_line_goes_through_safe_field(paths, monkeypatch):
    log, lane_dir = paths
    monkeypatch.setattr(_load(), "safe_field", lambda value: f"S{value}")

    assert run(argv(log, lane_dir))[0] == 0

    assert log.read_text(encoding="utf-8") == (
        f"- S{TIME} INCIDENT lane=Slane-a model=Smodel-a link=Sdraft layer=Slayer-a rule=Srule-a "
        "severity=Swarning evidence=Slogs/x.log\n"
    )


def test_record_returns_the_line_it_wrote(paths):
    log, _ = paths

    line = _load().record(log, None, {name: VALID[name] for name in FIELDS[1:]}, TIME)

    assert line == VALID_LINE.rstrip("\n")
    assert log.read_text(encoding="utf-8") == VALID_LINE


def test_a_crash_is_never_reported_as_recorded_and_never_echoes_its_text(paths, monkeypatch):
    log, lane_dir = paths

    def explode(*_):
        raise RuntimeError(MARKER)

    monkeypatch.setattr(_load(), "record", explode)

    assert run(argv(log, lane_dir)) == (2, "", "incident: crashed: RuntimeError\n")


# -- through a real process -------------------------------------------------------------------------------


def _process(arguments: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_the_script_records_and_prints_the_critical_line_when_run_as_a_process(paths):
    log, lane_dir = paths

    result = _process(argv(log, lane_dir, severity="critical"))

    assert (result.returncode, result.stdout, result.stderr) == (0, "incident: CRITICAL recorded\n", "")
    assert log.read_text(encoding="utf-8").endswith("severity=critical evidence=logs/x.log\n")


def test_the_script_exits_2_for_an_invalid_field_and_for_no_arguments(paths):
    log, lane_dir = paths

    bad = _process(argv(log, lane_dir, severity="high"))
    none = _process([])

    assert (bad.returncode, bad.stdout) == (2, "")
    assert bad.stderr == f"incident: invalid severity: {RULES['severity']}\n"
    assert none.returncode == 2
    assert "usage: record-incident.py" in none.stderr
