"""Append one checked lane event to an events file. Standard library only.

Usage:
    python emit-lane-event.py --events <file> --lane L --link K --status S --exit E --ref R [--time T]

A lane event is one compact JSON object with the keys ts, lane, link, status, exit and ref, in that order (the
format `filter-lane-events.py` enforces). This script composes the line from its arguments and asks that
script's own `check_line` whether it is a valid event; it adds no rule of its own, so there is one source of
truth. Only a line that passes is appended, LF ended, in one write; the file is never read or truncated, and
its folder is created if it is missing.

    --exit    a whole number, or the word `null` when there is none (a lane that has just started)
    --time    a UTC time, YYYY-MM-DDTHH:MM:SSZ (default: now)

The values come from the command line as plain strings and travel as JSON strings with every non-ASCII
character escaped, so a value that is not plain ASCII cannot pass the checks. Nothing of the input is ever
echoed: an error names the rule that was broken (`bad-lane`, `bad-status` ...), not the value.

Exit codes:
    0  written (nothing is printed)
    2  not written, and nothing was changed: bad arguments, an invalid event, an events file that cannot be
       written, or a crash of the script itself (named by its type, never its text)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import NoReturn, TextIO

WRITTEN = 0
USAGE = 2

EXIT_DIGITS = re.compile(r"[0-9]{1,9}")
TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"aididit.pack.scripts.{name.replace('-', '_')}", Path(__file__).with_name(f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_line = _load("filter-lane-events").check_line  # the one source of truth for what an event is


def _exit_value(text: str) -> int | str | None:
    """`null` is no exit code, plain ASCII digits are a whole number, anything else goes on as text so that
    check_line names it."""
    if text == "null":
        return None
    if EXIT_DIGITS.fullmatch(text):
        return int(text)
    return text


def compose(args: argparse.Namespace) -> bytes:
    """The event line (no ending) for the arguments, ASCII only."""
    event = {
        "ts": args.time if args.time is not None else datetime.now(UTC).strftime(TS_FORMAT),
        "lane": args.lane,
        "link": args.link,
        "status": args.status,
        "exit": _exit_value(args.exit),
        "ref": args.ref,
    }
    return json.dumps(event, separators=(",", ":")).encode("ascii")


def append(path: Path, line: bytes) -> None:
    """Add the line and its ending to the end of the file, in whole writes of an append-only descriptor."""
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags, 0o666)
    try:
        data = line + b"\n"
        while data:
            data = data[os.write(descriptor, data) :]
    finally:
        os.close(descriptor)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own message would repeat the text it could not read: print only a fixed line.
        self.print_usage(sys.stderr)
        self.exit(USAGE, "emit: bad arguments\n")


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = _Parser(
        prog="emit-lane-event.py", description="Append one checked lane event.", allow_abbrev=False
    )
    parser.add_argument("--events", type=Path, required=True, help="the events file to append to")
    for name in ("lane", "link", "status", "exit", "ref"):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--time", help="the event's UTC time (default: now)")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None, stdout: TextIO | None = None, stderr: TextIO | None = None
) -> int:
    args = _parse(argv)
    stderr = sys.stderr if stderr is None else stderr
    try:
        line = compose(args)
        rule = check_line(line)
        if rule is not None:
            stderr.write(f"emit: invalid event: {rule}\n")
            return USAGE
        append(args.events, line)
    except OSError:
        stderr.write("emit: could not write the events file\n")
        return USAGE
    except Exception as error:  # an emitter that crashed has written nothing it can vouch for: say so
        stderr.write(f"emit: crashed: {type(error).__name__}\n")
        return USAGE
    return WRITTEN


if __name__ == "__main__":
    sys.exit(main())
