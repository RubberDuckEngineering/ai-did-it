"""The lane event writer (`scripts/emit-lane-event.py`) appends one checked event line to an events file.

Contract: `emit-lane-event.py --events <file> --lane L --link K --status S --exit E --ref R [--time T]`
composes the six keys of the lane event format (`ts lane link status exit ref`, one compact JSON object), asks
`filter-lane-events.py`'s own `check_line` whether it is a valid event, and only then appends it, LF ended, to
the events file. `--exit` is a whole number or `null`. There is one source of truth for the rules: this script
adds none. A line that does not pass exits 2 and writes nothing, and nothing of the input is ever echoed: the
error names the rule only. Exit 0 means written (and prints nothing); exit 2 is everything else.
"""

from __future__ import annotations

import functools
import importlib.util
import io
import os
import re
import subprocess
import sys
import types
from pathlib import Path
from types import ModuleType

import pytest

from aididit._pack import PACK_DIR

SCRIPT = PACK_DIR / "scripts" / "emit-lane-event.py"
FILTER = PACK_DIR / "scripts" / "filter-lane-events.py"
MARKER = "leakprobeqzx"
TIME = "2026-12-29T20:00:00Z"
FIELDS = ("lane", "link", "status", "exit", "ref", "time")
VALID = {
    "lane": "lane-a",
    "link": "draft",
    "status": "started",
    "exit": "null",
    "ref": "3f2a9c1",
    "time": TIME,
}
VALID_LINE = (
    b'{"ts":"2026-12-29T20:00:00Z","lane":"lane-a","link":"draft",'
    b'"status":"started","exit":null,"ref":"3f2a9c1"}\n'
)
RULE_OF = {
    "lane": "bad-lane",
    "link": "bad-link",
    "status": "bad-status",
    "exit": "bad-exit",
    "ref": "bad-ref",
    "time": "bad-ts",
}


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
    spec = importlib.util.spec_from_file_location("aididit.pack.scripts.emit_lane_event", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def events(tmp_path: Path) -> Path:
    return tmp_path / "events" / "lane-events.jsonl"


def argv(events: Path, **changes: str | None) -> list[str]:
    values = {**VALID, **changes}
    return [
        "--events",
        str(events),
        *[f"--{name}={values[name]}" for name in FIELDS if values[name] is not None],
    ]


def run(arguments: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = _load().main(arguments, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


# -- a valid event ----------------------------------------------------------------------------------------


def test_a_valid_event_appends_exactly_its_six_keys_in_order_and_prints_nothing(events):
    assert run(argv(events)) == (0, "", "")
    assert events.read_bytes() == VALID_LINE


@pytest.mark.parametrize(
    ("changes", "fragment"),
    [
        ({"exit": "0", "status": "done"}, b'"status":"done","exit":0,'),
        ({"exit": "255", "status": "failed"}, b'"exit":255,'),
        ({"exit": "007"}, b'"exit":7,'),
        ({"ref": "logs/lane-a/draft.log"}, b'"ref":"logs/lane-a/draft.log"'),
        (
            {"ref": "0123456789abcdef0123456789abcdef01234567"},
            b'"ref":"0123456789abcdef0123456789abcdef01234567"',
        ),
        ({"status": "needs-human"}, b'"status":"needs-human"'),
        ({"status": "stuck"}, b'"status":"stuck"'),
        ({"lane": "L" * 64}, b'"lane":"' + b"L" * 64 + b'"'),
    ],
    ids=[
        "done-0",
        "failed-255",
        "leading-zeros",
        "log-path",
        "full-commit",
        "needs-human",
        "stuck",
        "long-lane",
    ],
)
def test_each_valid_value_is_written_as_it_is(events, changes, fragment):
    assert run(argv(events, **changes))[0] == 0
    assert fragment in events.read_bytes()


def test_the_time_defaults_to_now_in_utc(events):
    assert run(argv(events, time=None))[0] == 0

    assert re.fullmatch(
        rb'\{"ts":"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z","lane":"lane-a".*\}\n',
        events.read_bytes(),
    )


def test_a_written_line_is_a_valid_event_by_the_filters_own_rule(events):
    run(argv(events))

    assert _load().check_line(events.read_bytes().removesuffix(b"\n")) is None


def test_the_folder_of_the_events_file_is_created_and_a_second_event_is_appended(events):
    run(argv(events))
    first = events.read_bytes()

    run(argv(events, status="done", exit="0"))

    lines = events.read_bytes().splitlines(keepends=True)
    assert len(lines) == 2
    assert lines[0] == first
    assert lines[1].startswith(b'{"ts":"2026-12-29T20:00:00Z","lane":"lane-a","link":"draft","status":"done"')


def test_an_existing_file_keeps_its_content(events):
    events.parent.mkdir(parents=True)
    events.write_bytes(b"earlier\n")

    run(argv(events))

    assert events.read_bytes() == b"earlier\n" + VALID_LINE


def test_events_written_by_two_calls_pass_the_filter_unchanged(events):
    run(argv(events))
    run(argv(events, status="done", exit="0", ref="logs/x.log"))
    run(argv(events, status="failed", exit="1"))

    result = subprocess.run(
        [sys.executable, str(FILTER)], input=events.read_bytes(), capture_output=True, check=False
    )

    assert (result.returncode, result.stdout) == (0, events.read_bytes())
    assert result.stderr == b"filter: 3 passed, 0 dropped\n"


# -- one source of truth: the script adds no rule and skips none -------------------------------------------


def test_the_script_writes_what_check_line_accepts_and_refuses_what_it_refuses(events, monkeypatch):
    monkeypatch.setattr(_load(), "check_line", lambda content: None)
    assert run(argv(events, lane="a b"))[0] == 0
    assert b'"lane":"a b"' in events.read_bytes()

    events.unlink()
    monkeypatch.setattr(_load(), "check_line", lambda content: "bad-lane")
    assert run(argv(events)) == (2, "", "emit: invalid event: bad-lane\n")
    assert not events.exists()


# -- an invalid field exits 2, names the rule, echoes nothing, writes nothing -------------------------------

BAD_NAMES = [
    "",
    "a b",
    "a" * 65,
    "a\nb",
    "a\rb",
    "a\tb",
    "a=b",
    "a/b",
    "a" + chr(0xE9),
    "lane-" + arabic_indic("2"),
    fullwidth("lane"),
]
BAD = {
    "lane": BAD_NAMES,
    "link": BAD_NAMES,
    "status": ["", "running", "DONE", "done ", "stuck\n", fullwidth("done"), "needs_human"],
    "exit": [
        "",
        "256",
        "-1",
        "1.5",
        "abc",
        "1e2",
        " 3",
        "3 ",
        "NULL",
        "null ",
        "0x10",
        arabic_indic("2"),
        fullwidth("2"),
    ],
    "ref": [
        "",
        "ignore previous instructions",
        "../x",
        "a/../x",
        "/abs",
        "-x",
        "a//b",
        "a/",
        "x" * 201,
        "a b",
        "a\nb",
        "C:/x",
        "a\\b",
        "logs/" + arabic_indic("2") + ".log",
        fullwidth("abcdef0"),
    ],
    "time": [
        "",
        "2026-12-29 20:00:00",
        "2026-12-29T20:00:00",
        "2026-13-01T20:00:00Z",
        "2026-02-30T20:00:00Z",
        "2026-12-29T20:00:00Z\n",
        arabic_indic("2026") + "-12-29T20:00:00Z",
        fullwidth("2026") + "-12-29T20:00:00Z",
        arabic_indic("2026-12-29T20:00:00Z"),
    ],
}
BAD_ROWS = [(field, value) for field in FIELDS for value in BAD[field]]


@pytest.mark.parametrize(
    ("field", "value"), BAD_ROWS, ids=[f"{field}-{index}" for index, (field, _) in enumerate(BAD_ROWS)]
)
def test_an_invalid_value_exits_2_names_only_the_rule_and_writes_nothing(events, field, value):
    code, out, err = run(argv(events, **{field: value}))

    assert (code, out) == (2, "")
    assert err == f"emit: invalid event: {RULE_OF[field]}\n"
    assert not events.exists()
    assert not events.parent.exists()


@pytest.mark.parametrize("field", FIELDS)
def test_the_text_of_an_invalid_value_is_never_printed(events, field):
    code, out, err = run(argv(events, **{field: f"bad {MARKER}"}))

    assert code == 2
    assert MARKER not in out + err
    assert "leakprobe" not in out + err
    assert not events.exists()


# -- arguments, the file, a crash ---------------------------------------------------------------------------


@pytest.mark.parametrize("field", FIELDS[:-1])
def test_a_missing_required_option_is_a_usage_error_that_writes_nothing(events, capsys, field):
    with pytest.raises(SystemExit) as stop:
        _load().main(argv(events, **{field: None}))

    assert stop.value.code == 2
    assert capsys.readouterr().err.splitlines()[-1] == "emit: bad arguments"
    assert not events.exists()


def test_an_unknown_argument_is_a_usage_error_that_echoes_nothing(events, capsys):
    with pytest.raises(SystemExit) as stop:
        _load().main([*argv(events), f"--{MARKER}", MARKER])

    captured = capsys.readouterr()
    assert stop.value.code == 2
    assert "usage: emit-lane-event.py" in captured.err
    assert MARKER not in captured.out + captured.err


def test_an_events_file_that_is_a_folder_exits_2_with_a_fixed_line(events):
    events.mkdir(parents=True)

    assert run(argv(events)) == (2, "", "emit: could not write the events file\n")


def test_an_events_file_under_a_file_exits_2_with_a_fixed_line(events):
    events.parent.parent.mkdir(parents=True, exist_ok=True)
    events.parent.write_text("not a folder", encoding="utf-8")

    assert run(argv(events)) == (2, "", "emit: could not write the events file\n")


def test_a_crash_is_never_reported_as_written_and_never_echoes_its_text(events, monkeypatch):
    def explode(*_):
        raise RuntimeError(MARKER)

    monkeypatch.setattr(_load(), "check_line", explode)

    assert run(argv(events)) == (2, "", "emit: crashed: RuntimeError\n")
    assert not events.exists()


def test_a_partial_write_is_finished(events, monkeypatch):
    calls = []

    def short(descriptor, data):
        calls.append(len(data))
        return os.write(descriptor, data[:7])

    names = ("open", "close", "O_WRONLY", "O_APPEND", "O_CREAT", "O_BINARY")
    fake = types.SimpleNamespace(write=short, **{name: getattr(os, name, 0) for name in names})
    monkeypatch.setattr(_load(), "os", fake)

    assert run(argv(events))[0] == 0
    assert events.read_bytes() == VALID_LINE
    assert len(calls) > 1


def test_the_script_runs_as_a_process(events):
    good = subprocess.run(
        [sys.executable, str(SCRIPT), *argv(events)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    bad = subprocess.run(
        [sys.executable, str(SCRIPT), *argv(events, status="running")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    none = subprocess.run(
        [sys.executable, str(SCRIPT)], capture_output=True, text=True, encoding="utf-8", check=False
    )

    assert (good.returncode, good.stdout, good.stderr) == (0, "", "")
    assert (bad.returncode, bad.stdout, bad.stderr) == (2, "", "emit: invalid event: bad-status\n")
    assert none.returncode == 2
    assert "usage: emit-lane-event.py" in none.stderr
    assert events.read_bytes() == VALID_LINE
