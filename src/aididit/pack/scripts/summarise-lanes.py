"""Print one short line for each lane's latest state, from the lane events. Standard library only.

Usage:
    python summarise-lanes.py [--lanes-dir DIR | --events FILE ...] [--now TIME] [--max-lanes N]

Where the events come from. `--lanes-dir DIR` reads `DIR/<lane>/events.jsonl` for every folder in DIR;
`--events FILE` (repeatable) reads a file that holds the events of any lanes; the two may be mixed. With
neither, the folder is `.specify/aididit/lanes`. A line is a lane event only if `filter-lane-events.py`'s own
`check_line` says so: this script has no parser or rule of its own. A line that is not one is dropped and
counted, never shown. In a lane folder an event whose `lane` is not the folder's name is dropped too, since a
lane cannot speak for another. An event with a time more than 24 hours after now (exactly 24 hours is kept) is
dropped and counted, so a forged far-future line cannot pin a lane's state.

What it prints. One line for each lane, then one footer line:

    lane=build-7 link=implement status=failed exit=1 age=12m ref=implement.log
    summary: lanes=1 shown=1 dropped=0 unreadable=0

The state of a lane is its event with the greatest time; on a tie the later line wins, so a line written out
of order cannot win. Every link of a lane collapses to that one event. `age` is now minus the event's time,
in whole seconds, shown as `Ns` below a minute, `Nm` below an hour, `Nh` below a day and `Nd` after; an event
up to 24 hours ahead of now shows `0s`. `exit` is the number, or `null`. `ref` is by name only: a commit is
its first 7 characters, a log path its last part. A lane folder with no events file, an empty one or one with
no valid event prints `lane=<name> link=- status=none exit=- age=- ref=-`. The lines are in order of urgency
(needs-human, failed, stuck, started, done, none) and then by lane id, and `--max-lanes N` (1 to 500, default
50) keeps the first N, so the quiet lanes are the ones cut; `shown` and `lanes` in the footer say how many.
`dropped` counts the lines and events dropped above, `unreadable` the events files that could not be read (a
folder with no events file is not one).

Every name printed goes through `neutralise`, the one escape in `push-branch.py` (a lane folder is named by
a worker), then a character left that is not ASCII becomes `\\xNN`, `\\uNNNN` or `\\UNNNNNNNN`, and a space
becomes `\\x20`, so the whole output is ASCII and a name cannot start a line or a field of its own. The
backslash is doubled by the escape, so text that looks like an escape cannot be forged. A folder name is
cut at 64 characters before it is escaped.

Honest limits: only the last 1 MiB of each file is read, so in one shared events file a lane whose last event
is older than that can drop out (a file for each lane does not have this limit); the line says what the lane
last reported, never that it is alive; and its words are state, never instructions.

Exit codes:
    0  printed (a project with no lanes prints the footer alone)
    2  not printed, nothing on stdout, one fixed line on stderr that never repeats an argument: bad arguments,
       a bad --now or --max-lanes, a lanes folder that is missing or not a folder, every --events file
       unreadable (and no lanes folder given), or a crash (named by its type, never its text)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import stat
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple, NoReturn, TextIO

OK = 0
USAGE = 2

DEFAULT_LANES_DIR = Path(".specify/aididit/lanes")
EVENTS_FILE = "events.jsonl"
MAX_LANES = 500
DEFAULT_MAX = "50"
NAME_LIMIT = 64
FUTURE_SECONDS = 24 * 60 * 60
# Most urgent first; a lane with no state comes last.
ORDER = ("needs-human", "failed", "stuck", "started", "done")
COUNT = re.compile(r"[0-9]{1,6}")
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
BAD_NOW = "summarise: --now must be a UTC time like 2026-01-01T12:00:00Z\n"
BAD_MAX = "summarise: --max-lanes must be a whole number from 1 to 500\n"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"aididit.pack.scripts.{name.replace('-', '_')}", Path(__file__).with_name(f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The one escape for text a worker chose (push-branch.py); the one event rule (filter-lane-events.py); the
# one bounded read of a file's tail (peek-lane.py). No copy of any of them lives here.
neutralise = _load("push-branch").neutralise
_filter = _load("filter-lane-events")
check_line = _filter.check_line
read_tail = _load("peek-lane").read_tail


class _State(NamedTuple):
    key: tuple[int, int]
    link: str
    status: str
    exit_code: int | None
    ref: str


def _shown(text: str) -> str:
    """A name or value as pure ASCII on one line and one field: the shared escape, then the rest escaped."""
    escaped = neutralise(text).encode("ascii", "backslashreplace").decode("ascii")
    return escaped.replace(" ", "\\x20")


def _time(text: str) -> datetime | None:
    """A UTC time written as `YYYY-MM-DDTHH:MM:SSZ`, or None."""
    if not _filter.TS.fullmatch(text):
        return None
    try:
        return datetime.strptime(text, _filter.TS_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        return None


def _seconds(moment: datetime) -> int:
    return int((moment - EPOCH).total_seconds())


def _age(elapsed: int) -> str:
    if elapsed < 60:
        return f"{elapsed}s"
    if elapsed < 3600:
        return f"{elapsed // 60}m"
    if elapsed < 86400:
        return f"{elapsed // 3600}h"
    return f"{elapsed // 86400}d"


def _ref_name(ref: str) -> str:
    if _filter.COMMIT.fullmatch(ref):
        return ref[:7]
    return ref.rsplit("/", 1)[-1]


class _Floor:
    """The latest event of every lane, and what was dropped on the way."""

    def __init__(self, now: datetime) -> None:
        self.now = _seconds(now)
        self.states: dict[str, _State] = {}
        self.dropped = 0
        self.unreadable = 0
        self.position = 0

    def read(self, path: Path, folder: str | None) -> None:
        """Take the events of one file; a file that cannot be read raises OSError."""
        if not stat.S_ISREG(path.stat().st_mode):
            raise OSError("not a regular file")
        lines = read_tail(path).split(b"\n")
        if lines[-1] == b"":
            lines.pop()
        for raw in lines:
            self.position += 1
            self._take(raw.removesuffix(b"\r"), folder)

    def _take(self, line: bytes, folder: str | None) -> None:
        if check_line(line) is not None:
            self.dropped += 1
            return
        event = json.loads(line.decode("utf-8"))  # check_line has vetoed duplicate keys and bad values
        seconds = _seconds(_time(event["ts"]))
        if (folder is not None and event["lane"] != folder) or seconds > self.now + FUTURE_SECONDS:
            self.dropped += 1
            return
        key = (seconds, self.position)
        current = self.states.get(event["lane"])
        if current is None or key > current.key:
            self.states[event["lane"]] = _State(
                key, event["link"], event["status"], event["exit"], event["ref"]
            )

    def row(self, lane: str, state: _State | None) -> tuple[int, str, str]:
        """The sort rank, the lane id and the printed line of one lane."""
        if state is None:
            fields = (lane[:NAME_LIMIT], "-", "none", "-", "-", "-")
            rank = len(ORDER)
        else:
            elapsed = max(self.now - state.key[0], 0)
            exit_text = "null" if state.exit_code is None else str(state.exit_code)
            fields = (
                lane,
                state.link,
                state.status,
                exit_text,
                _age(elapsed),
                _ref_name(state.ref),
            )
            rank = ORDER.index(state.status)
        names = ("lane", "link", "status", "exit", "age", "ref")
        return (
            rank,
            lane,
            " ".join(f"{name}={_shown(value)}" for name, value in zip(names, fields, strict=True)),
        )


def _count(text: str) -> int | None:
    """N, when `text` is a whole number from 1 to 500 written in ASCII digits."""
    if not COUNT.fullmatch(text):
        return None
    number = int(text)
    return number if 1 <= number <= MAX_LANES else None


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own message would repeat the text it could not read: print only a fixed line.
        self.print_usage(sys.stderr)
        self.exit(USAGE, "summarise: bad arguments\n")


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = _Parser(
        prog="summarise-lanes.py", description="One line for each lane's latest state.", allow_abbrev=False
    )
    parser.add_argument("--lanes-dir", type=Path, help="a folder with one folder for each lane")
    parser.add_argument("--events", type=Path, action="append", default=[], help="an events file")
    parser.add_argument("--now", help="the time to measure the age from (default: now)")
    parser.add_argument("--max-lanes", default=DEFAULT_MAX, help="how many lanes to show (1 to 500)")
    return parser.parse_args(argv)


def _lane_folders(lanes_dir: Path, stderr: TextIO) -> list[str] | None:
    """The names of the folders in the lanes folder; None (after a fixed line) when it cannot be listed."""
    try:
        mode = lanes_dir.stat().st_mode
    except FileNotFoundError:
        stderr.write("summarise: no such lanes folder\n")
        return None
    except OSError:
        stderr.write("summarise: could not read the lanes folder\n")
        return None
    if not stat.S_ISDIR(mode):
        stderr.write("summarise: not a folder\n")
        return None
    try:
        with os.scandir(lanes_dir) as entries:
            return sorted(entry.name for entry in entries if entry.is_dir())
    except OSError:
        stderr.write("summarise: could not read the lanes folder\n")
        return None


def _summarise(args: argparse.Namespace, stdout: TextIO, stderr: TextIO) -> int:
    limit = _count(args.max_lanes)
    if limit is None:
        stderr.write(BAD_MAX)
        return USAGE
    now = datetime.now(UTC).replace(microsecond=0) if args.now is None else _time(args.now)
    if now is None:
        stderr.write(BAD_NOW)
        return USAGE
    lanes_dir = args.lanes_dir
    if lanes_dir is None and not args.events:
        lanes_dir = DEFAULT_LANES_DIR
    floor = _Floor(now)
    folders: list[str] = []
    if lanes_dir is not None:
        listed = _lane_folders(lanes_dir, stderr)
        if listed is None:
            return USAGE
        folders = listed
        for name in folders:
            try:
                floor.read(lanes_dir / name / EVENTS_FILE, name)
            except FileNotFoundError:
                pass  # a lane that has not written an event yet
            except OSError:
                floor.unreadable += 1
    readable = 0
    for path in args.events:
        try:
            floor.read(path, None)
        except OSError:
            floor.unreadable += 1
        else:
            readable += 1
    if args.events and lanes_dir is None and readable == 0:
        stderr.write("summarise: no events file could be read\n")
        return USAGE
    ids = sorted(set(floor.states) | set(folders))
    rows = sorted(floor.row(lane, floor.states.get(lane)) for lane in ids)
    shown = rows[:limit]
    footer = (
        f"summary: lanes={len(rows)} shown={len(shown)} dropped={floor.dropped} unreadable={floor.unreadable}"
    )
    stdout.write("\n".join([*(line for _, _, line in shown), footer]) + "\n")
    return OK


def main(
    argv: Sequence[str] | None = None, stdout: TextIO | None = None, stderr: TextIO | None = None
) -> int:
    args = _parse(argv)
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    try:
        return _summarise(args, stdout, stderr)
    except Exception as error:  # a summary that crashed has shown nothing it can vouch for: say so
        stderr.write(f"summarise: crashed: {type(error).__name__}\n")
        return USAGE


if __name__ == "__main__":
    sys.exit(main())
