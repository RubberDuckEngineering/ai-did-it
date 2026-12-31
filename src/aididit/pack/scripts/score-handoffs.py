"""Print how often each handoff contract's check failed, from the HANDOFFCHECK log. Standard library only.

Usage:
    python score-handoffs.py --log FILE [--log FILE ...]

Where the checks come from. `validate-handoff.py --log FILE` appends one line to FILE for every check that
reached a verdict (exit 0, 1 or 3):

    - 2026-12-29T14:44Z HANDOFFCHECK contract=panel-verdict version=1 result=failed errors=2

The file may be a ledger that holds other entries too: a line without the word HANDOFFCHECK is some other
entry and is ignored, even when it is not valid UTF-8 (the word is looked for in the bytes, before anything is
decoded). A line that holds the word but is not exactly a line the validator writes (any other field, a bad
number, `ok` with errors, `failed` with none, an attempt above its limit, a time that is not a real date,
text after the line, invalid UTF-8) is malformed: it is counted and never shown. A line longer than 4096 bytes
is judged on its first 4096 bytes: with the word in them it is malformed, without it it is ignored. Lines end
at LF, with one CR before it removed (the validator writes CRLF on Windows); a lone CR or any other separator
is part of the line. The whole of each file is read, one line at a time, so no old line is missed.

What it prints. One line for each (contract, version), in order of contract name and then version number,
then one footer line:

    contract=panel-verdict version=1 checks=12 failed=3 rate=25.0%
    summary: pairs=1 checks=12 failed=3 malformed=0 unreadable=0 overflow=0

The rate is PER CHECK, retries included: a handoff sent back twice and then accepted is three checks, two of
them failed, so a contract that is retried a lot reads as failing a lot even when every handoff passes in the
end. It is not a share of handoffs: the log line holds no lane, no handoff and no id, so handoffs cannot be
told apart, and this script does not guess. `rate` is failed over checks, as a percentage with one decimal,
rounded half up. At most 500 pairs are listed. The footer's `checks` and `failed` are the sums of the lines
shown above it; `overflow` counts the valid check lines left out because their pair came after the 500th, and
those are in neither sum. `unreadable` counts the --log files that could not be read, `malformed` the lines
above. Only a contract name and a version number that matched a strict ASCII pattern are ever printed, so
the whole output is ASCII and nothing a worker wrote is repeated.

Honest limits: a check that exits 2 (a usage error or a crash) writes no line, so it is in no rate; a ledger
that was cut or rotated has lost its old checks; and the log is not authenticated, so anyone who can write
to the file can add or remove lines and this script cannot tell.

Exit codes:
    0  printed (a log with no checks prints the footer alone); the exit code never reflects a high rate
    2  not printed, nothing on stdout, one fixed line on stderr that never repeats an argument: bad
       arguments, no --log, every --log file unreadable, or a crash (named by its type, never its text)
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, NoReturn, TextIO

OK = 0
USAGE = 2
MAX_LINE = 4096
MAX_PAIRS = 500
WORD = b"HANDOFFCHECK"
TIME_FORMAT = "%Y-%m-%dT%H:%MZ"
NUMBER = rb"(?:0|[1-9][0-9]{0,5})"
TRY = rb"[1-9][0-9]?"
CHECK = re.compile(
    rb"- (?P<time>[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}Z) HANDOFFCHECK "
    rb"contract=(?P<contract>[a-z][a-z0-9-]{0,63}) version=(?P<version>" + NUMBER + rb") "
    rb"result=(?P<result>ok|failed) errors=(?P<errors>" + NUMBER + rb")"
    rb"(?: attempt=(?P<attempt>" + TRY + rb") max=(?P<max>" + TRY + rb"))?"
)


def _check(line: bytes) -> tuple[str, int, bool] | None:
    """(contract, version, failed) when `line` is exactly a line the validator writes, else None."""
    match = CHECK.fullmatch(line)
    if match is None:
        return None
    failed = match["result"] == b"failed"
    if failed != (match["errors"] != b"0"):
        return None
    if match["attempt"] is not None and int(match["attempt"]) > int(match["max"]):
        return None
    try:
        datetime.strptime(match["time"].decode("ascii"), TIME_FORMAT)
    except ValueError:
        return None
    return match["contract"].decode("ascii"), int(match["version"]), failed


class _Tally:
    def __init__(self) -> None:
        self.pairs: dict[tuple[str, int], list[int]] = {}
        self.malformed = 0
        self.overflow = 0
        self.unreadable = 0

    def add(self, line: bytes) -> None:
        result = _check(line)
        if result is None:
            self.malformed += 1
            return
        contract, version, failed = result
        counts = self.pairs.get((contract, version))
        if counts is None:
            if len(self.pairs) >= MAX_PAIRS:
                self.overflow += 1
                return
            counts = self.pairs[(contract, version)] = [0, 0]
        counts[0] += 1
        counts[1] += failed

    def read(self, handle: BinaryIO) -> None:
        """Every line of the file; a line over MAX_LINE is judged on its first MAX_LINE bytes."""
        while chunk := handle.readline(MAX_LINE + 1):
            if len(chunk) > MAX_LINE and not chunk.endswith(b"\n"):
                self.malformed += WORD in chunk[:MAX_LINE]
                while chunk and not chunk.endswith(b"\n"):  # drain the rest of the line
                    chunk = handle.readline(MAX_LINE + 1)
                continue
            line = chunk.removesuffix(b"\n").removesuffix(b"\r")
            if WORD in line:
                self.add(line)


def _rate(failed: int, checks: int) -> str:
    """failed over checks as N.N%, in whole tenths, half up (no float)."""
    tenths = (failed * 2000 + checks) // (2 * checks)
    return f"{tenths // 10}.{tenths % 10}%"


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own message would repeat the text it could not read: print only a fixed line.
        self.print_usage(sys.stderr)
        self.exit(USAGE, "score: bad arguments\n")


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = _Parser(
        prog="score-handoffs.py",
        description="How often each handoff contract's check failed, from the log.",
        allow_abbrev=False,
    )
    parser.add_argument("--log", type=Path, action="append", required=True, help="a HANDOFFCHECK log file")
    return parser.parse_args(argv)


def _score(args: argparse.Namespace, stdout: TextIO, stderr: TextIO) -> int:
    tally = _Tally()
    readable = 0
    for path in args.log:
        try:
            with path.open("rb") as handle:
                tally.read(handle)
        except OSError:
            tally.unreadable += 1
        else:
            readable += 1
    if readable == 0:
        stderr.write("score: no log could be read\n")
        return USAGE
    rows = sorted(tally.pairs.items())
    lines = [
        f"contract={contract} version={version} checks={checks} failed={failed} rate={_rate(failed, checks)}"
        for (contract, version), (checks, failed) in rows
    ]
    checks = sum(counts[0] for _, counts in rows)
    failed = sum(counts[1] for _, counts in rows)
    lines.append(
        f"summary: pairs={len(rows)} checks={checks} failed={failed} malformed={tally.malformed} "
        f"unreadable={tally.unreadable} overflow={tally.overflow}"
    )
    stdout.write("\n".join(lines) + "\n")
    return OK


def main(
    argv: Sequence[str] | None = None, stdout: TextIO | None = None, stderr: TextIO | None = None
) -> int:
    args = _parse(argv)
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    try:
        return _score(args, stdout, stderr)
    except Exception as error:  # a score that crashed has shown nothing it can vouch for: say so
        stderr.write(f"score: crashed: {type(error).__name__}\n")
        return USAGE


if __name__ == "__main__":
    sys.exit(main())
