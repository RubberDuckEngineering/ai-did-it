"""Append one incident record to an append-only log kept outside the lane folder. Standard library only.

Usage:
    python record-incident.py --log <file> --lane-dir <dir> --lane L --model M --link K --layer Y --rule R
        --severity S --evidence E [--time T]

One record is one line, in this fixed order, every value passed through the shared `safe_field`:

    - <time> INCIDENT lane=<lane> model=<model> link=<link> layer=<layer> rule=<rule>
      severity=<severity> evidence=<evidence>          (all on one line)

Every field is checked against a fixed ASCII pattern before anything is written:

    time      a UTC time, YYYY-MM-DDTHH:MM:SSZ, a real date and time (--time; the current time when left out)
    lane      1 to 64 characters of A-Z a-z 0-9 . _ -
    model     the same: an alias, never a real model name
    link      the same
    layer     the same (a pattern, not a list: the layers that will report are not fixed yet)
    rule      the same
    severity  critical, warning or info, in lower case
    evidence  a relative path (at most 200 characters of A-Z a-z 0-9 . _ / -, not starting with / or -, no
              empty, "." or ".." part), or `none`, which is such a path

The log must not sit inside the lane's own folder (--lane-dir): a lane writes there, so a record kept there
would be lost with the lane, or could be changed by it. The log's real path is compared with the folder's,
links and ".." followed, by path parts (a sibling folder whose name starts with the lane's is outside). The
log's folder is created if it is missing, and the log is only ever opened for append.

A `critical` record also prints one fixed line on stdout, `incident: CRITICAL recorded`, which a caller can
act on; `warning` and `info` print nothing. Nothing from the input is ever echoed: an error names only the
field and the fixed rule it broke.

Exit codes:
    0  recorded
    2  not recorded, and nothing written: bad arguments, an invalid field, a log inside the lane folder, a
       log that cannot be written, or a crash of the script itself (named by its type, never its text)
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import NoReturn, TextIO

RECORDED = 0
USAGE = 2

FIELDS = ("time", "lane", "model", "link", "layer", "rule", "severity", "evidence")
NAME_FIELDS = ("lane", "model", "link", "layer", "rule")
NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")
TS = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
SEVERITIES = ("critical", "warning", "info")
EVIDENCE = re.compile(r"[A-Za-z0-9._][A-Za-z0-9._/-]{0,199}")
NOT_A_PART = ("", ".", "..")
NAME_RULE = "must be 1 to 64 characters of A-Z a-z 0-9 . _ -"
RULE_TEXT = {
    "time": "must be a UTC time, YYYY-MM-DDTHH:MM:SSZ",
    "severity": "must be critical, warning or info",
    "evidence": (
        "must be none or a relative path of A-Z a-z 0-9 . _ / - (at most 200 characters, "
        "no leading / or -, no empty, . or .. part)"
    ),
    **dict.fromkeys(NAME_FIELDS, NAME_RULE),
}
CRITICAL_LINE = "incident: CRITICAL recorded"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"aididit.pack.scripts.{name.replace('-', '_')}", Path(__file__).with_name(f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


safe_field = _load("push-branch").safe_field  # one function for every script that writes a ledger line


class Invalid(ValueError):
    """A field breaks its rule; `field` is the field's name, never its value."""

    def __init__(self, field: str):
        super().__init__(field)
        self.field = field


class Refused(Exception):
    """The log is inside the lane folder."""


def _ts_ok(value: str) -> bool:
    if not TS.fullmatch(value):
        return False
    try:
        datetime.strptime(value, TS_FORMAT)
    except ValueError:
        return False
    return True


def _valid(field: str, value: str) -> bool:
    if field == "time":
        return _ts_ok(value)
    if field == "severity":
        return value in SEVERITIES
    if field == "evidence":
        return EVIDENCE.fullmatch(value) is not None and not any(
            part in NOT_A_PART for part in value.split("/")
        )
    return NAME.fullmatch(value) is not None


def first_invalid(values: Mapping[str, str]) -> str | None:
    """The first field, in the fixed order, that breaks its rule, or None."""
    return next((field for field in FIELDS if not _valid(field, values[field])), None)


def _inside(log: Path, lane_dir: Path) -> bool:
    target, lane = log.resolve(), lane_dir.resolve()
    return target == lane or lane in target.parents


def record(log: Path, lane_dir: Path | None, fields: Mapping[str, str], time: str | None = None) -> str:
    """Validate, then append one record and return its line (no ending).

    Raises Invalid or Refused before anything is touched, and OSError when the log cannot be written."""
    values = {"time": time if time is not None else datetime.now(UTC).strftime(TS_FORMAT), **fields}
    bad = first_invalid(values)
    if bad is not None:
        raise Invalid(bad)
    if lane_dir is not None and _inside(log, lane_dir):
        raise Refused
    line = f"- {safe_field(values['time'])} INCIDENT " + " ".join(
        f"{name}={safe_field(values[name])}" for name in FIELDS[1:]
    )
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")
    return line


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own message would repeat the text it could not read: print only a fixed line.
        self.print_usage(sys.stderr)
        self.exit(USAGE, "incident: bad arguments\n")


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = _Parser(prog="record-incident.py", description="Append one incident record.", allow_abbrev=False)
    parser.add_argument("--log", type=Path, required=True, help="the append-only incident log")
    parser.add_argument(
        "--lane-dir", type=Path, required=True, help="the lane's own folder: the log must be outside"
    )
    for name in FIELDS[1:]:
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--time", help="the incident's UTC time (default: now)")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None, stdout: TextIO | None = None, stderr: TextIO | None = None
) -> int:
    args = _parse(argv)
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    fields = {name: getattr(args, name) for name in FIELDS[1:]}
    try:
        record(args.log, args.lane_dir, fields, args.time)
    except Invalid as bad:
        stderr.write(f"incident: invalid {bad.field}: {RULE_TEXT[bad.field]}\n")
        return USAGE
    except Refused:
        stderr.write("incident: log is inside the lane folder\n")
        return USAGE
    except OSError:
        stderr.write("incident: could not write the log\n")
        return USAGE
    except Exception as error:  # a recorder that crashed has recorded nothing: say so, name only the type
        stderr.write(f"incident: crashed: {type(error).__name__}\n")
        return USAGE
    if fields["severity"] == "critical":
        stdout.write(CRITICAL_LINE + "\n")
    return RECORDED


if __name__ == "__main__":
    sys.exit(main())
