"""The lane summary (`scripts/summarise-lanes.py`) prints one short line for each lane's latest state.

Contract: `summarise-lanes.py [--lanes-dir DIR | --events FILE ...] [--now TIME] [--max-lanes N]` reads the
lane events (`DIR/<lane>/events.jsonl`, or events files) with the filter's own rule (`check_line`) and prints
one line for each lane, `lane=<id> link=<link> status=<status> exit=<n|null> age=<Ns|Nm|Nh|Nd> ref=<name>`,
then one footer line, `summary: lanes=<n> shown=<n> dropped=<n> unreadable=<n>`. The latest state of a lane is
its event with the greatest time (the later line on a tie); the most urgent lanes come first. An event more
than 24 hours after now is dropped and counted. Everything printed is ASCII, and a lane folder name, which
a worker may have chosen, goes through the shared escape and stays on one line. Exit 0 printed, 2 could not
run (nothing on stdout, one fixed line on stderr that never repeats an argument).

Characters that cannot be typed are spelled as code points, so no row can hide in this file.
"""

from __future__ import annotations

import functools
import importlib.util
import io
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

import pytest

from aididit._pack import PACK_DIR

SCRIPT = PACK_DIR / "scripts" / "summarise-lanes.py"
MARKER = "leakprobeqzx"
NOW = "2026-01-01T12:00:00Z"
NOW_DT = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
FORMAT = "%Y-%m-%dT%H:%M:%SZ"
BACKSLASH = chr(92)
COMMIT = "3fa9c1d5e8b24a6f90c1d2e3f4a5b6c7d8e9f001"
NONE_LINE = "lane={lane} link=- status=none exit=- age=- ref=-"
FOOTER = "summary: lanes={lanes} shown={shown} dropped={dropped} unreadable={unreadable}"


@functools.cache
def _load() -> ModuleType:
    """Load the hyphenated script under the package's namespace: coverage matches `aididit` by module name."""
    spec = importlib.util.spec_from_file_location("aididit.pack.scripts.summarise_lanes", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def esc(code: int) -> str:
    """What the shared escape writes for a character of this code point."""
    if code < 0x100:
        return f"{BACKSLASH}x{code:02x}"
    return f"{BACKSLASH}u{code:04x}" if code < 0x10000 else f"{BACKSLASH}U{code:08x}"


def at(seconds_before_now: int) -> str:
    return (NOW_DT - timedelta(seconds=seconds_before_now)).strftime(FORMAT)


def ev(
    ts: str = "2026-01-01T11:00:00Z",
    lane: str = "build-7",
    link: str = "implement",
    status: str = "done",
    exit_code: int | None = 0,
    ref: str = "implement.log",
) -> str:
    return json.dumps(
        {"ts": ts, "lane": lane, "link": link, "status": status, "exit": exit_code, "ref": ref},
        separators=(",", ":"),
    )


def put(lanes: Path, name: str, *lines: str) -> Path:
    """A lane folder with an events file holding these lines."""
    folder = lanes / name
    folder.mkdir(parents=True)
    path = folder / "events.jsonl"
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8") if lines else b"")
    return path


def events_file(tmp_path: Path, name: str, *lines: str) -> Path:
    path = tmp_path / name
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8") if lines else b"")
    return path


def run(*argv: str, now: str | None = NOW) -> tuple[int, str, str]:
    extra = ["--now", now] if now is not None else []
    out, err = io.StringIO(), io.StringIO()
    code = _load().main([*argv, *extra], stdout=out, stderr=err)
    assert out.getvalue().isascii(), "the summary is pure ASCII"
    return code, out.getvalue(), err.getvalue()


def footer(lanes: int, shown: int | None = None, dropped: int = 0, unreadable: int = 0) -> str:
    return FOOTER.format(
        lanes=lanes, shown=lanes if shown is None else shown, dropped=dropped, unreadable=unreadable
    )


@pytest.fixture
def lanes(tmp_path: Path) -> Path:
    path = tmp_path / "lanes"
    path.mkdir()
    return path


# -- the format ---------------------------------------------------------------------------------------


def test_three_lanes_print_one_line_each_most_urgent_first_and_a_footer(lanes):
    put(lanes, "build-7", ev(at(12 * 60), "build-7", "implement", "failed", 1, "logs/implement.log"))
    put(lanes, "docs-2", ev(at(3 * 3600), "docs-2", "handoff-check", "needs-human", 3, "handoff.json"))
    put(lanes, "api-4", ev(at(45), "api-4", "review", "started", None, COMMIT))

    code, out, err = run("--lanes-dir", str(lanes))

    assert (code, err) == (0, "")
    assert out.split("\n") == [
        "lane=docs-2 link=handoff-check status=needs-human exit=3 age=3h ref=handoff.json",
        "lane=build-7 link=implement status=failed exit=1 age=12m ref=implement.log",
        "lane=api-4 link=review status=started exit=null age=45s ref=3fa9c1d",
        footer(3),
        "",
    ]


def test_an_events_file_with_many_lanes_and_links_gives_the_latest_event_of_each_lane(tmp_path):
    path = events_file(
        tmp_path,
        "all.jsonl",
        ev(at(600), "a-1", "implement", "done", 0, "implement.log"),
        ev(at(300), "a-1", "review", "started", None, "review.log"),
        ev(at(900), "b-2", "implement", "failed", 1, "implement.log"),
    )

    code, out, _ = run("--events", str(path))

    assert code == 0
    assert out.split("\n") == [
        "lane=b-2 link=implement status=failed exit=1 age=15m ref=implement.log",
        "lane=a-1 link=review status=started exit=null age=5m ref=review.log",
        footer(2),
        "",
    ]


def test_a_line_that_comes_later_in_the_file_but_has_an_earlier_time_cannot_win(lanes):
    put(lanes, "a-1", ev(at(100), "a-1", "review", "started", None), ev(at(500), "a-1", "implement", "done"))

    _, out, _ = run("--lanes-dir", str(lanes))

    assert out.split("\n")[0].startswith("lane=a-1 link=review status=started ")


def test_two_events_at_the_same_second_give_the_later_line(lanes):
    put(lanes, "a-1", ev(at(100), "a-1", "implement", "done"), ev(at(100), "a-1", "review", "failed", 1))

    _, out, _ = run("--lanes-dir", str(lanes))

    assert out.split("\n")[0].startswith("lane=a-1 link=review status=failed ")


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (0, "0s"),
        (59, "59s"),
        (60, "1m"),
        (3599, "59m"),
        (3600, "1h"),
        (86399, "23h"),
        (86400, "1d"),
        (3 * 86400 + 5, "3d"),
        (-1, "0s"),
        (-3600, "0s"),
    ],
)
def test_the_age_has_a_fixed_unit_at_each_boundary(lanes, seconds, text):
    put(lanes, "a-1", ev(at(seconds), "a-1"))

    _, out, _ = run("--lanes-dir", str(lanes))

    assert out.split("\n")[0].split(" ")[4] == f"age={text}"


@pytest.mark.parametrize(
    ("ref", "shown"),
    [
        (COMMIT, "3fa9c1d"),
        ("3fa9c1d", "3fa9c1d"),
        ("abcdef0123456789", "abcdef0"),
        ("implement.log", "implement.log"),
        ("lanes/a-1/logs/step.log", "step.log"),
    ],
)
def test_a_ref_is_shown_by_name_only(lanes, ref, shown):
    put(lanes, "a-1", ev(at(10), "a-1", ref=ref))

    _, out, _ = run("--lanes-dir", str(lanes))

    assert out.split("\n")[0].endswith(f" ref={shown}")


@pytest.mark.parametrize(("code", "text"), [(0, "0"), (1, "1"), (255, "255"), (None, "null")])
def test_the_exit_is_a_number_or_null(lanes, code, text):
    put(lanes, "a-1", ev(at(10), "a-1", exit_code=code))

    _, out, _ = run("--lanes-dir", str(lanes))

    assert out.split("\n")[0].split(" ")[3] == f"exit={text}"


def test_lanes_are_ordered_by_urgency_and_then_by_id(tmp_path):
    names = [
        ("z-done", "done"),
        ("a-done", "done"),
        ("m-stuck", "stuck"),
        ("b-started", "started"),
        ("c-failed", "failed"),
        ("d-human", "needs-human"),
        ("e-failed", "failed"),
    ]
    path = events_file(tmp_path, "all.jsonl", *(ev(at(50), lane, status=status) for lane, status in names))

    _, out, _ = run("--events", str(path))

    assert [line.split(" ")[0] for line in out.split("\n")[:-2]] == [
        "lane=d-human",
        "lane=c-failed",
        "lane=e-failed",
        "lane=m-stuck",
        "lane=b-started",
        "lane=a-done",
        "lane=z-done",
    ]


def test_max_lanes_cuts_the_quiet_lanes_after_the_sort(tmp_path):
    path = events_file(
        tmp_path,
        "all.jsonl",
        ev(at(50), "a-done", status="done"),
        ev(at(50), "b-done", status="done"),
        ev(at(50), "y-human", status="needs-human"),
        ev(at(50), "z-failed", status="failed", exit_code=1),
    )

    _, out, _ = run("--events", str(path), "--max-lanes", "2")

    assert [line.split(" ")[0] for line in out.split("\n")[:-2]] == ["lane=y-human", "lane=z-failed"]
    assert out.split("\n")[-2] == footer(4, shown=2)


def test_by_default_at_most_fifty_lanes_are_shown(tmp_path):
    path = events_file(tmp_path, "all.jsonl", *(ev(at(5), f"lane-{n:03d}") for n in range(51)))

    _, out, _ = run("--events", str(path))

    assert len(out.split("\n")) == 52
    assert out.split("\n")[-2] == footer(51, shown=50)


def test_a_lane_with_no_state_prints_a_none_line(lanes):
    (lanes / "quiet-1").mkdir()
    put(lanes, "empty-2")
    put(lanes, "bad-3", "not json", ev(lane="bad-3", ref="../a"))

    code, out, _ = run("--lanes-dir", str(lanes))

    assert code == 0
    assert out.split("\n") == [
        NONE_LINE.format(lane="bad-3"),
        NONE_LINE.format(lane="empty-2"),
        NONE_LINE.format(lane="quiet-1"),
        footer(3, dropped=2),
        "",
    ]


def test_no_lane_folders_print_only_the_footer(lanes):
    code, out, _ = run("--lanes-dir", str(lanes))

    assert (code, out) == (0, footer(0) + "\n")


def test_folders_and_events_files_can_be_mixed_and_a_lane_in_both_keeps_its_newest_event(lanes, tmp_path):
    put(lanes, "f-1", ev(at(100), "f-1", "implement", "done"))
    put(lanes, "s-1", ev(at(900), "s-1", "implement", "done"))
    shared = events_file(
        tmp_path,
        "shared.jsonl",
        ev(at(30), "e-1", "review", "started", None),
        ev(at(60), "s-1", "review", "failed", 2),
    )

    code, out, _ = run("--lanes-dir", str(lanes), "--events", str(shared))

    assert code == 0
    assert out.split("\n") == [
        "lane=s-1 link=review status=failed exit=2 age=1m ref=implement.log",
        "lane=e-1 link=review status=started exit=null age=30s ref=implement.log",
        "lane=f-1 link=implement status=done exit=0 age=1m ref=implement.log",
        footer(3),
        "",
    ]


def test_the_default_folder_is_the_lanes_folder_under_the_project(tmp_path, monkeypatch):
    put(tmp_path / ".specify" / "aididit" / "lanes", "a-1", ev(at(10), "a-1"))
    monkeypatch.chdir(tmp_path)

    code, out, _ = run()

    assert code == 0
    assert out.split("\n")[0].startswith("lane=a-1 ")


# -- the filter's rules, the lane folder, the future ----------------------------------------------------


def test_lines_that_break_the_filters_rule_are_counted_and_never_shown(tmp_path):
    extra = json.loads(ev(at(10), "x-1"))
    extra["note"] = MARKER
    valid_with_crlf = ev(at(20), "ok-1").encode("utf-8") + b"\r"
    rest = '"lane":"x-1","link":"a","status":"done","exit":0,"ref":"a.log"'
    duplicate = f'{{"ts":"{NOW}","ts":"{NOW}",{rest}}}'.encode()
    data = b"\n".join(
        [
            b"not json at all " + MARKER.encode(),
            json.dumps(extra).encode(),
            ev(at(10), "x-1", ref="../" + MARKER).encode(),
            ev(at(10), "x-1", ref="a" * 600).encode(),
            b"\xff\xfe" + MARKER.encode(),
            duplicate,
            b"",
            valid_with_crlf,
            ev(at(5), "ok-2").encode(),
        ]
    )
    path = tmp_path / "all.jsonl"
    path.write_bytes(data + b"\n")

    code, out, _ = run("--events", str(path))

    assert code == 0
    assert MARKER not in out
    assert out.split("\n")[-2] == footer(2, dropped=7)
    assert [line.split(" ")[0] for line in out.split("\n")[:-2]] == ["lane=ok-1", "lane=ok-2"]


def test_an_event_that_names_another_lane_than_its_folder_is_dropped(lanes):
    put(lanes, "a-1", ev(at(10), "b-2", status="failed"), ev(at(20), "a-1", "review", "started", None))
    put(lanes, "c-3", ev(at(10), "a-1", status="failed"))

    _, out, _ = run("--lanes-dir", str(lanes))

    assert out.split("\n") == [
        "lane=a-1 link=review status=started exit=null age=20s ref=implement.log",
        NONE_LINE.format(lane="c-3"),
        footer(2, dropped=2),
        "",
    ]


def test_an_event_exactly_24_hours_after_now_is_kept_and_one_second_more_is_dropped(lanes):
    put(lanes, "in-1", ev(at(-86400), "in-1"))
    put(lanes, "out-2", ev(at(-86401), "out-2"))

    _, out, _ = run("--lanes-dir", str(lanes))

    assert out.split("\n") == [
        "lane=in-1 link=implement status=done exit=0 age=0s ref=implement.log",
        NONE_LINE.format(lane="out-2"),
        footer(2, dropped=1),
        "",
    ]


def test_a_forged_far_future_event_does_not_pin_the_lane_and_is_counted(lanes):
    put(
        lanes,
        "a-1",
        ev(at(3600), "a-1", "implement", "done"),
        ev("2999-12-31T23:59:59Z", "a-1", "x", "failed", 1),
    )

    _, out, _ = run("--lanes-dir", str(lanes))

    assert out.split("\n") == [
        "lane=a-1 link=implement status=done exit=0 age=1h ref=implement.log",
        footer(1, dropped=1),
        "",
    ]


def test_an_events_file_with_only_a_far_future_event_shows_no_lane(tmp_path):
    path = events_file(tmp_path, "all.jsonl", ev("2999-12-31T23:59:59Z", "a-1"))

    _, out, _ = run("--events", str(path))

    assert out == footer(0, dropped=1) + "\n"


def test_only_the_last_mebibyte_of_a_file_is_read(tmp_path):
    padding = [ev(at(5), "busy-1", ref="a" * 150)] * 8000
    path = events_file(tmp_path, "all.jsonl", ev(at(900), "old-1", status="failed", exit_code=1), *padding)
    assert path.stat().st_size > 1024 * 1024

    _, out, _ = run("--events", str(path))

    assert out.split("\n")[0].startswith("lane=busy-1 ")
    assert out.split("\n")[-2] == footer(1)


def test_a_symbolic_link_to_an_events_file_is_followed(lanes, tmp_path):
    target = events_file(tmp_path, "real.jsonl", ev(at(10), "a-1"))
    folder = lanes / "a-1"
    folder.mkdir()
    try:
        os.symlink(target, folder / "events.jsonl")
    except OSError:
        pytest.skip("no symbolic links here")

    _, out, _ = run("--lanes-dir", str(lanes))

    assert out.split("\n")[0].startswith("lane=a-1 link=implement ")


# -- unreadable and missing -----------------------------------------------------------------------------


def test_a_directory_named_like_the_events_file_is_unreadable_and_counted(lanes):
    (lanes / "a-1" / "events.jsonl").mkdir(parents=True)

    code, out, _ = run("--lanes-dir", str(lanes))

    assert code == 0
    assert out.split("\n") == [NONE_LINE.format(lane="a-1"), footer(1, unreadable=1), ""]


def test_one_missing_events_file_among_readable_ones_is_counted_and_the_rest_is_shown(tmp_path):
    good = events_file(tmp_path, "good.jsonl", ev(at(10), "a-1"))

    code, out, _ = run("--events", str(tmp_path / "missing.jsonl"), "--events", str(good))

    assert code == 0
    assert out.split("\n")[-2] == footer(1, unreadable=1)


def test_when_no_events_file_can_be_read_nothing_is_printed_and_it_exits_2(tmp_path):
    code, out, err = run("--events", str(tmp_path / f"{MARKER}.jsonl"), "--events", str(tmp_path))

    assert (code, out) == (2, "")
    assert err == "summarise: no events file could be read\n"


@pytest.mark.parametrize("kind", ["missing", "file"])
def test_a_lanes_folder_that_is_missing_or_not_a_folder_exits_2_and_prints_nothing(tmp_path, kind):
    path = tmp_path / f"{MARKER}"
    if kind == "file":
        path.write_bytes(b"x")

    code, out, err = run("--lanes-dir", str(path))

    assert (code, out) == (2, "")
    assert err == ("summarise: no such lanes folder\n" if kind == "missing" else "summarise: not a folder\n")
    assert MARKER not in err


def test_the_default_folder_missing_exits_2(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    code, out, err = run()

    assert (code, out, err) == (2, "", "summarise: no such lanes folder\n")


def test_a_crash_exits_2_names_only_its_type_and_prints_nothing_on_stdout(lanes, monkeypatch):
    put(lanes, "a-1", ev(at(10), "a-1"))

    def boom(_path):
        raise RuntimeError(MARKER)

    monkeypatch.setattr(_load(), "read_tail", boom)

    code, out, err = run("--lanes-dir", str(lanes))

    assert (code, out, err) == (2, "", "summarise: crashed: RuntimeError\n")


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="os.devnull is the reserved name nul on Windows, which a link in a folder does not reach as a "
    "device file; a folder named like the events file covers not-a-regular-file on every system",
)
def test_a_file_that_is_not_a_regular_file_is_unreadable_and_counted(lanes):
    null = Path(os.devnull)
    if not null.exists() or null.is_file():
        pytest.skip("no device file here")
    folder = lanes / "a-1"
    folder.mkdir()
    try:
        os.symlink(null, folder / "events.jsonl")
    except OSError:
        pytest.skip("no symbolic links here")

    code, out, _ = run("--lanes-dir", str(lanes))

    assert code == 0
    assert out.split("\n") == [NONE_LINE.format(lane="a-1"), footer(1, unreadable=1), ""]


def test_an_events_file_that_is_not_a_regular_file_cannot_be_read_and_exits_2():
    if not Path(os.devnull).exists() or Path(os.devnull).is_file():
        pytest.skip("no device file here")

    code, out, err = run("--events", os.devnull)

    assert (code, out) == (2, "")
    assert err == "summarise: no events file could be read\n"


def test_a_last_line_without_a_line_feed_is_still_an_event(tmp_path):
    path = tmp_path / "all.jsonl"
    path.write_bytes((ev(at(20), "a-1") + "\n" + ev(at(10), "a-2")).encode("utf-8"))

    _, out, _ = run("--events", str(path))

    assert [line.split(" ")[0] for line in out.split("\n")[:-2]] == ["lane=a-1", "lane=a-2"]
    assert out.split("\n")[-2] == footer(2)


def test_a_line_of_512_bytes_with_a_carriage_return_after_it_is_kept(tmp_path):
    body = ev(at(10), "a-1")
    line = body.encode("utf-8") + b" " * (512 - len(body)) + b"\r"
    assert len(line) == 513
    path = tmp_path / "all.jsonl"
    path.write_bytes(line + b"\n")

    _, out, _ = run("--events", str(path))

    assert out.split("\n") == [
        "lane=a-1 link=implement status=done exit=0 age=10s ref=implement.log",
        footer(1),
        "",
    ]


def test_a_line_of_513_bytes_is_dropped_even_with_no_carriage_return(tmp_path):
    body = ev(at(10), "a-1")
    path = tmp_path / "all.jsonl"
    path.write_bytes(body.encode("utf-8") + b" " * (513 - len(body)) + b"\n")

    _, out, _ = run("--events", str(path))

    assert out == footer(0, dropped=1) + "\n"


def test_a_lanes_folder_that_cannot_be_inspected_exits_2_and_prints_nothing(lanes, monkeypatch):
    real_stat = Path.stat

    def refuse(self, *args, **kwargs):
        if self == lanes:
            raise PermissionError(MARKER)
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", refuse)

    code, out, err = run("--lanes-dir", str(lanes))

    assert (code, out) == (2, "")
    assert err == "summarise: could not read the lanes folder\n"


def test_a_lanes_folder_that_cannot_be_listed_exits_2_and_prints_nothing(lanes, monkeypatch):
    def refuse(_path):
        raise PermissionError(MARKER)

    monkeypatch.setattr(os, "scandir", refuse)

    code, out, err = run("--lanes-dir", str(lanes))

    assert (code, out) == (2, "")
    assert err == "summarise: could not read the lanes folder\n"


# -- arguments ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        "2026-01-01",
        "2026-13-01T00:00:00Z",
        "2026-01-01T12:00:00+00:00",
        "2026-01-01T12:00:00Z ",
        MARKER,
        "2026-01-01T12:00:0" + chr(0x661) + "Z",
    ],
)
def test_a_bad_now_exits_2_and_is_not_echoed(lanes, bad):
    code, out, err = run("--lanes-dir", str(lanes), now=bad)

    assert (code, out) == (2, "")
    assert err == "summarise: --now must be a UTC time like 2026-01-01T12:00:00Z\n"


@pytest.mark.parametrize("bad", ["0", "501", "abc", "-1", "1.5", "+5", chr(0x663), MARKER, ""])
def test_a_bad_max_lanes_exits_2_and_is_not_echoed(lanes, bad):
    code, out, err = run("--lanes-dir", str(lanes), "--max-lanes", bad)

    assert (code, out) == (2, "")
    assert err == "summarise: --max-lanes must be a whole number from 1 to 500\n"


@pytest.mark.parametrize("good", ["1", "500", "007"])
def test_max_lanes_accepts_one_to_five_hundred(lanes, good):
    assert run("--lanes-dir", str(lanes), "--max-lanes", good)[0] == 0


def test_an_unknown_argument_exits_2_with_a_fixed_line_and_never_echoes_it():
    done = subprocess.run(
        [sys.executable, str(SCRIPT), f"--{MARKER}", MARKER],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )

    assert (done.returncode, done.stdout) == (2, "")
    assert done.stderr.endswith("summarise: bad arguments\n")
    assert MARKER not in done.stderr


def test_an_unknown_argument_in_process_exits_2_with_a_usage_line_and_the_fixed_line(capsys):
    with pytest.raises(SystemExit) as stopped:
        _load().main([f"--{MARKER}", MARKER])

    shown = capsys.readouterr()
    assert (stopped.value.code, shown.out) == (2, "")
    assert shown.err.startswith("usage: summarise-lanes.py")
    assert shown.err.endswith("summarise: bad arguments\n")
    assert MARKER not in shown.err


def test_the_script_runs_on_its_own_and_prints_the_summary(lanes):
    put(lanes, "a-1", ev(at(30), "a-1", status="stuck", exit_code=None))

    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--lanes-dir", str(lanes), "--now", NOW],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )

    assert done.returncode == 0
    assert done.stdout == (
        "lane=a-1 link=implement status=stuck exit=null age=30s ref=implement.log\n" + footer(1) + "\n"
    )
    assert done.stderr == ""


# -- the escape -----------------------------------------------------------------------------------------


def test_a_lane_folder_named_with_odd_characters_every_system_allows_is_shown_escaped(lanes):
    name = "x" + chr(0xE0041) + chr(0x202E) + "lane=evil status=done" + chr(0xE9)
    (lanes / name).mkdir()

    code, out, _ = run("--lanes-dir", str(lanes))

    shown = "x" + esc(0xE0041) + esc(0x202E) + "lane=evil" + esc(0x20) + "status=done" + esc(0xE9)
    assert code == 0
    assert out.split("\n") == [NONE_LINE.format(lane=shown), footer(1), ""]


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows refuses an escape character, a line feed and a backslash in a folder name",
)
def test_a_lane_folder_named_to_forge_a_line_is_shown_escaped_on_one_line(lanes):
    name = (
        "x"
        + chr(0xE0041)
        + chr(0x202E)
        + chr(0x1B)
        + "[2J"
        + chr(10)
        + "lane=evil status=done"
        + chr(0xE9)
        + BACKSLASH
        + "x41"
    )
    (lanes / name).mkdir()

    code, out, _ = run("--lanes-dir", str(lanes))

    shown = (
        "x"
        + esc(0xE0041)
        + esc(0x202E)
        + esc(0x1B)
        + "[2J"
        + esc(10)
        + "lane=evil"
        + esc(0x20)
        + "status=done"
        + esc(0xE9)
        + BACKSLASH * 2
        + "x41"
    )
    assert code == 0
    assert chr(0x1B) not in out
    assert out.split("\n") == [NONE_LINE.format(lane=shown), footer(1), ""]


def test_a_long_folder_name_is_cut_at_64_characters_before_it_is_escaped_on_every_system(lanes):
    (lanes / ("a" * 200)).mkdir()
    (lanes / ("b" * 63 + chr(0xE9) * 5)).mkdir()

    _, out, _ = run("--lanes-dir", str(lanes))

    assert out.split("\n") == [
        NONE_LINE.format(lane="a" * 64),
        NONE_LINE.format(lane="b" * 63 + esc(0xE9)),
        footer(2),
        "",
    ]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows refuses a control character in a folder name")
def test_a_long_folder_name_is_cut_at_64_characters_before_it_is_escaped(lanes):
    (lanes / ("a" * 200)).mkdir()
    (lanes / ("b" * 63 + chr(7) * 5)).mkdir()

    _, out, _ = run("--lanes-dir", str(lanes))

    assert out.split("\n")[:2] == [
        NONE_LINE.format(lane="a" * 64),
        NONE_LINE.format(lane="b" * 63 + esc(7)),
    ]


def test_a_json_escape_in_a_lane_value_is_shown_as_the_character_it_means(tmp_path):
    raw = ev(at(10), "api-4").replace('"api-4"', '"' + BACKSLASH + 'u0061pi-4"')
    path = tmp_path / "all.jsonl"
    path.write_bytes(raw.encode("ascii") + b"\n")
    assert BACKSLASH.encode() in path.read_bytes()

    _, out, _ = run("--events", str(path))

    assert out.split("\n")[0].startswith("lane=api-4 ")


# -- one source of truth --------------------------------------------------------------------------------


def test_the_script_reuses_the_filters_rule_and_the_shared_escape():
    module = _load()

    assert Path(module.check_line.__code__.co_filename).name == "filter-lane-events.py"
    assert Path(module.neutralise.__code__.co_filename).name == "push-branch.py"
    assert Path(module.read_tail.__code__.co_filename).name == "peek-lane.py"
