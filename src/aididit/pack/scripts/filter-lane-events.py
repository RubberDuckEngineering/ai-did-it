"""Let only well-formed lane events through, and drop and count the rest. Standard library only, any OS.

Usage:
    <events> | python filter-lane-events.py [--burst N] [--summary] [--log <file>] [--incident-log <file>]

Worker output is evidence, not instructions, so the lane event stream has no free-text field. A line is a
lane event only if it is one JSON object with exactly these six keys (none missing, none extra, no key
twice), each value matching its rule:

    ts      a UTC time, YYYY-MM-DDTHH:MM:SSZ, a real date and time
    lane    1 to 64 characters of A-Z a-z 0-9 . _ -
    link    the same (the pack's link names are not enforced: the set may grow)
    status  one of started, done, failed, needs-human, stuck
    exit    an integer 0 to 255, or null (any status may carry null)
    ref     a commit (7 to 40 lower-case hex digits) or a relative log path (up to 200 characters of
            A-Z a-z 0-9 . _ / -, not starting with / or -, no empty, "." or ".." part)

A line is at most 512 bytes (its line ending, LF or CRLF, not counted), valid UTF-8, and not empty. No value
can hold a space, a newline or any control character, so none can carry a sentence.

A valid line goes to stdout unchanged, line ending included, and is flushed at once, so a Monitor in front
of a stream never waits for a buffer. A dropped line is never printed, nor any part of it: stderr gets one
line, `filter: dropped line <N>: <rule>`, N counting every input line from 1, and the rule one of

    not-json not-object duplicate-key key-set bad-ts bad-lane bad-link bad-status bad-exit bad-ref
    too-long not-utf8 empty

When a line breaks several rules the first in that order of checks is named (length, empty, UTF-8, JSON,
object, the key set, then ts, lane, link, status, exit, ref). At the end of the input one line,
`filter: <valid> passed, <dropped> dropped`; with --summary one `filter: rule <name>: <count>` line more for
each rule that fired.

--burst N: when more than N lines have been dropped (counted by lines, never by time) one line,
`filter: BURST <dropped> dropped`, is printed the first time, and the exit code is 3. --burst 0 makes any
drop a burst. With --log, one ledger-style line is appended at the end:

    - <UTC time> LANEFILTER passed=<n> dropped=<n> burst=yes|no

--incident-log <file>: when the burst fires, one warning record is appended to that log at that moment,
through record-incident.py, with fixed words only (lane, model, link and evidence `none`, layer `stream`,
rule `burst`): nothing comes from a dropped line. If it cannot be written the filter says so once
(`filter: incident log not written`), keeps passing lines, and exits 2 at the end.

Exit codes:
    0  every line passed
    1  some line was dropped, and there was no burst
    2  bad arguments, or the filter itself failed (a crash is never reported as clean; its line names
       the kind of error and never its text, which could carry input), or an incident log was not written
    3  burst
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO, NamedTuple, TextIO

CLEAN = 0
DROPPED = 1
USAGE = 2
BURST = 3

MAX_LINE_BYTES = 512
# One byte more than a longest line with its CRLF: a read that fills it without an ending is too long.
READ_BYTES = MAX_LINE_BYTES + 3
RULES = (
    "not-json",
    "not-object",
    "duplicate-key",
    "key-set",
    "bad-ts",
    "bad-lane",
    "bad-link",
    "bad-status",
    "bad-exit",
    "bad-ref",
    "too-long",
    "not-utf8",
    "empty",
)
KEYS = frozenset({"ts", "lane", "link", "status", "exit", "ref"})
STATUSES = ("started", "done", "failed", "needs-human", "stuck")
# [0-9], not \d: in a str pattern \d matches every Unicode digit, and strptime accepts those too.
TS = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")
COMMIT = re.compile(r"[0-9a-f]{7,40}")
LOG_PATH = re.compile(r"[A-Za-z0-9._][A-Za-z0-9._/-]{0,199}")
NOT_A_PART = ("", ".", "..")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"aididit.pack.scripts.{name.replace('-', '_')}", Path(__file__).with_name(f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


safe_field = _load("push-branch").safe_field  # one function for every script that writes a ledger line


incident = _load("record-incident")
# The record a burst leaves: fixed words only, nothing from a dropped line, and no lane folder to compare
# the log with (the filter does not know the lane).
BURST_INCIDENT = {
    "lane": "none",
    "model": "none",
    "link": "none",
    "layer": "stream",
    "rule": "burst",
    "severity": "warning",
    "evidence": "none",
}


class Counts(NamedTuple):
    passed: int
    dropped: int
    burst: bool
    by_rule: dict[str, int]
    incident_failed: bool = False


class _DuplicateKey(ValueError):
    """A JSON object names the same key twice."""


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    if len({key for key, _ in pairs}) != len(pairs):
        raise _DuplicateKey
    return dict(pairs)


def _ts_ok(value: object) -> bool:
    if not isinstance(value, str) or not TS.fullmatch(value):
        return False
    try:
        datetime.strptime(value, TS_FORMAT)
    except ValueError:
        return False
    return True


def _name_ok(value: object) -> bool:
    return isinstance(value, str) and NAME.fullmatch(value) is not None


def _status_ok(value: object) -> bool:
    return isinstance(value, str) and value in STATUSES


def _exit_ok(value: object) -> bool:
    return value is None or (type(value) is int and 0 <= value <= 255)


def _ref_ok(value: object) -> bool:
    if not isinstance(value, str):
        return False
    if COMMIT.fullmatch(value):
        return True
    return LOG_PATH.fullmatch(value) is not None and not any(part in NOT_A_PART for part in value.split("/"))


def check_line(content: bytes) -> str | None:
    """The rule a line (without its ending) breaks, or None when it is a valid lane event."""
    if len(content) > MAX_LINE_BYTES:
        return "too-long"
    if not content.strip():
        return "empty"
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        return "not-utf8"
    try:
        value = json.loads(text, object_pairs_hook=_no_duplicates)
    except _DuplicateKey:
        return "duplicate-key"
    except (json.JSONDecodeError, RecursionError):
        return "not-json"
    if not isinstance(value, dict):
        return "not-object"
    if value.keys() != KEYS:
        return "key-set"
    checks = (
        ("bad-ts", _ts_ok(value["ts"])),
        ("bad-lane", _name_ok(value["lane"])),
        ("bad-link", _name_ok(value["link"])),
        ("bad-status", _status_ok(value["status"])),
        ("bad-exit", _exit_ok(value["exit"])),
        ("bad-ref", _ref_ok(value["ref"])),
    )
    return next((rule for rule, holds in checks if not holds), None)


def read_lines(stream: BinaryIO) -> Iterator[bytes | None]:
    """Each input line with its ending; None for a line over the limit, skipped without being kept."""
    while chunk := stream.readline(READ_BYTES):
        if chunk.endswith(b"\n") or len(chunk) < READ_BYTES:
            yield chunk
            continue
        while chunk and not chunk.endswith(b"\n"):
            chunk = stream.readline(READ_BYTES)
        yield None


def _record_burst(incident_log: Path) -> bool:
    """Append the burst's one warning record; False when the log cannot be written."""
    try:
        incident.record(incident_log, None, BURST_INCIDENT)
    except OSError:
        return False
    return True


def filter_stream(
    stdin: BinaryIO, stdout: BinaryIO, stderr: TextIO, burst: int | None, incident_log: Path | None = None
) -> Counts:
    """Pass the valid lines, report the others by number and rule, and count both."""
    passed, dropped, burst_seen, incident_failed = 0, 0, False, False
    by_rule = dict.fromkeys(RULES, 0)
    for number, raw in enumerate(read_lines(stdin), start=1):
        rule = "too-long" if raw is None else check_line(raw.removesuffix(b"\n").removesuffix(b"\r"))
        if rule is None:
            stdout.write(raw)
            stdout.flush()
            passed += 1
            continue
        dropped += 1
        by_rule[rule] += 1
        stderr.write(f"filter: dropped line {number}: {rule}\n")
        stderr.flush()
        if burst is not None and dropped > burst and not burst_seen:
            burst_seen = True
            stderr.write(f"filter: BURST {dropped} dropped\n")
            stderr.flush()
            if incident_log is not None and not _record_burst(incident_log):
                incident_failed = True
                stderr.write("filter: incident log not written\n")
                stderr.flush()
    return Counts(passed, dropped, burst_seen, by_rule, incident_failed)


def log_line(passed: int, dropped: int, burst: bool, now: datetime) -> str:
    """One ledger-style line for a run, every value reduced to a safe field first."""
    stamp = now.strftime("%Y-%m-%dT%H:%MZ")
    return (
        f"- {stamp} LANEFILTER passed={safe_field(str(passed))} dropped={safe_field(str(dropped))} "
        f"burst={safe_field('yes' if burst else 'no')}"
    )


def _count(text: str) -> int:
    try:
        number = int(text)
    except ValueError:
        number = -1
    if number < 0:
        raise argparse.ArgumentTypeError(f"{text!r} is not a count of zero or more")
    return number


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="filter-lane-events.py", description="Pass well-formed lane events, drop and count the rest."
    )
    parser.add_argument("--burst", type=_count, help="exit 3 when more than this many lines are dropped")
    parser.add_argument("--summary", action="store_true", help="also count each rule that fired")
    parser.add_argument("--log", type=Path, help="append one ledger-style line for the run to this file")
    parser.add_argument(
        "--incident-log", type=Path, help="append one warning record to this log when a burst fires"
    )
    return parser.parse_args(argv)


def _report(counts: Counts, summary: bool, stderr: TextIO) -> None:
    stderr.write(f"filter: {counts.passed} passed, {counts.dropped} dropped\n")
    if summary:
        for rule in RULES:
            if counts.by_rule[rule]:
                stderr.write(f"filter: rule {rule}: {counts.by_rule[rule]}\n")
    stderr.flush()


def main(
    argv: Sequence[str] | None = None,
    stdin: BinaryIO | None = None,
    stdout: BinaryIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    if stderr is None:
        # A text stream on Windows writes CRLF for every LF and encodes with the ANSI code page. Every line
        # this filter writes ends in LF, and a Monitor or a ledger reading it expects that, so set it first.
        sys.stderr.reconfigure(encoding="utf-8", newline="\n")
    args = _parse(argv)
    stdin = sys.stdin.buffer if stdin is None else stdin
    stdout = sys.stdout.buffer if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    try:
        counts = filter_stream(stdin, stdout, stderr, args.burst, args.incident_log)
        _report(counts, args.summary, stderr)
        if args.log:
            args.log.parent.mkdir(parents=True, exist_ok=True)
            with args.log.open("a", encoding="utf-8") as handle:
                handle.write(log_line(counts.passed, counts.dropped, counts.burst, datetime.now(UTC)) + "\n")
    except Exception as error:  # a filter that crashed has checked nothing: never report it as clean
        stderr.write(f"filter: crashed: {type(error).__name__}\n")
        stderr.flush()
        return USAGE
    if counts.incident_failed:
        return USAGE
    if counts.burst:
        return BURST
    return DROPPED if counts.dropped else CLEAN


if __name__ == "__main__":
    sys.exit(main())
