#!/usr/bin/env python3
"""Read every lane's ledger and print what to resume, start or ask about.

Assemble runs this at the start of a run (Phase 0e). It uses only Python's standard library, so it
runs the same on every OS. Usage:

    python .specify/extensions/aididit/scripts/resume-scan.py [--lanes-dir DIR]
        [--batch-size N] [--max-parallel M]
    python .specify/extensions/aididit/scripts/resume-scan.py --boot-id

One line per lane that needs attention, in lane-id order:

    RESUME <lane> <link> cut-off=<n> [batch=<k>]   the link started and never finished
    NEXT <lane> <link> [batch=<k>]                 the link before it finished and this one never began
    ASK <lane> <link> cut-off=<n>                  cut off twice in a row: stop and ask the human
    HELD <lane> <link>                             already asked about and not restarted since
    RUNNING <lane> <link>                          its process is still alive: leave it alone
    AWAIT-MERGE <lane> deliver                     Deliver is done and the merge check is the human's
    UNREADABLE <lane> ledger.md reason=not-utf-8   the ledger is not valid UTF-8: reported, left alone
    UNREADABLE <lane> ledger.md reason=<Class>     the ledger could not be read: the exception CLASS name

A lane is named by its folder, and anyone with the box can make a folder: the name is shown escaped (a
character that hides, forges a line or passes for a tag prints as `\\xNN`, `\\uNNNN` or `\\UNNNNNNNN`).

A ledger line ends at a line feed (or CRLF) and nowhere else: a free-text line that holds U+2028, a lone CR or
another line break is one line, so it cannot start an entry the lane never wrote.

An unreadable ledger is REPORTED, not read with replacement characters and not guessed at: the lane is
named (never the bytes), nothing is started or asked for it, and every other lane is scanned as usual. It is
a line for a person, like HELD, so it never makes the exit code 1 on its own. A ledger that cannot be read
at all (a folder where the file should be, no permission, a link that loops, any other OSError) is reported
the same way with the exception CLASS name as the reason, such as `reason=PermissionError`: never what the
exception said, which can hold a path or part of the file.

Exit 0 means nothing needs starting or asking. Exit 1 means at least one RESUME, NEXT or ASK line.
A lane that ended prints nothing, and a box nothing interrupted prints no RESUME, NEXT or ASK line
(at most RUNNING, HELD or AWAIT-MERGE lines). It reads only the end of each ledger: a FINISH entry
missing from the middle of a lane whose later links ran is not flagged. The entry lines it reads are
defined in `shared/lane-contract.md` section 3.

A `REBUILT` entry, written by `rebuild-lanes.py` for a lane it recreated from a remote branch, says the
work before its `link` is on the branch and `link` has not begun on this box. The scan reads it as the
next link to start (`NEXT`), counts it as no attempt, and invents no FINISH or START.

A link counts as running only when its SPAWNED entry carries a `boot=` marker equal to the current
machine's boot marker and its pid is alive. After a reboot the old pid can belong to an unrelated
process, so a marker from another boot, or no marker at all, means not running. `--boot-id` prints
the current marker (exit 3 and no output when the platform cannot supply one).

The caller must pass `--max-parallel` from `lanes.max_parallel`; without it the batch is not capped by the
project's limit (`--batch-size` alone is used as given). The script does not read the project's config.
"""

from __future__ import annotations

import argparse
import ctypes
import importlib.util
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple


def _load(name: str):
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(f"aididit.pack.scripts.{name.replace('-', '_')}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_push_branch = _load("push-branch")
neutralise = _push_branch.neutralise  # a lane folder's name is shown escaped, never as it came
split_lines = _push_branch.split_lines  # a ledger line ends at a line feed (or CRLF) and nowhere else
read_exact = _push_branch.read_exact

CHAIN = ("ideate", "draft", "iterate", "deliver", "investigate", "tidy")
KINDS = ("START", "FINISH", "SPAWNED", "ASKED", "REBUILT")
ACTIONABLE = ("RESUME", "NEXT", "ASK")
ACTIONS = (*ACTIONABLE, "HELD", "RUNNING", "AWAIT-MERGE")
UNREADABLE = "UNREADABLE"  # a report, not an action: the lane's ledger cannot be read
CUT_OFF_LIMIT = 2
ENTRY = re.compile(rf"^- \S+ ({'|'.join(KINDS)})((?: \S+=\S*)*)(?: .*)?$")
ENDS = {("ideate", "declined"), ("ideate", "discharged"), ("tidy", None)}
BOOT_ID_FILE = Path("/proc/sys/kernel/random/boot_id")
MAC_BOOT_TIME = re.compile(r"\bsec = (\d+)")
WINDOWS_PREFIX = "win:"
WINDOWS_TOLERANCE_MINUTES = 1
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259


class Entry(NamedTuple):
    kind: str
    link: str
    fields: dict[str, str]


def parse(text: str) -> list[Entry]:
    """The entry lines of one ledger; free text and malformed lines are not entries."""
    entries = []
    for line in split_lines(text):
        match = ENTRY.match(line)
        if not match:
            continue
        fields = dict(token.split("=", 1) for token in match.group(2).split())
        if fields.get("link") in CHAIN:
            entries.append(Entry(match.group(1), fields["link"], fields))
    return entries


def _kernel32():
    """The Windows system library; only called where `ctypes.windll` exists."""
    return ctypes.windll.kernel32


def _windows_pid_alive(pid: int, kernel32) -> bool:
    """Whether a process is still running. Signal 0 is Ctrl+C there, so ask the system instead."""
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid)
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def _posix_pid_alive(pid: int, kill: Callable[[int, int], None]) -> bool:
    try:
        kill(pid, 0)
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False
    return True


def _pid_alive(pid: int, platform: str | None = None, kill=os.kill, kernel32=None) -> bool:
    """Whether a process with this pid is running now, on this OS."""
    if pid < 1:
        return False
    if (platform or sys.platform) == "win32":
        return _windows_pid_alive(pid, kernel32 or _kernel32())
    return _posix_pid_alive(pid, kill)


def _boot_id(platform: str | None = None, kernel32=None, now: Callable[[], float] = time.time) -> str:
    """A marker that is the same for the whole life of one boot and differs after a restart, or ''."""
    platform = platform or sys.platform
    try:
        if platform.startswith("linux"):
            return BOOT_ID_FILE.read_text(encoding="utf-8").strip()
        if platform == "darwin":
            out = subprocess.run(
                ["sysctl", "-n", "kern.boottime"], capture_output=True, text=True, check=True
            ).stdout
            seconds = MAC_BOOT_TIME.search(out)
            return f"mac:{seconds.group(1)}" if seconds else ""
        if platform == "win32":
            kernel32 = kernel32 or _kernel32()
            kernel32.GetTickCount64.restype = ctypes.c_ulonglong
            booted = now() - kernel32.GetTickCount64() / 1000
            return f"{WINDOWS_PREFIX}{round(booted / 60)}"
    except (OSError, subprocess.CalledProcessError):
        return ""
    return ""


def _same_boot(recorded: str, current: str) -> bool:
    """Whether a recorded marker is from the current boot. A Windows boot time is measured, so allow
    a minute of drift; every other marker must match exactly. No marker, and a marker that does not parse
    (a ledger line cut off mid-write), never matches, so the link is resumed instead of the scan crashing."""
    if not recorded or not current:
        return False
    if recorded.startswith(WINDOWS_PREFIX) and current.startswith(WINDOWS_PREFIX):
        try:
            gap = abs(int(recorded[len(WINDOWS_PREFIX) :]) - int(current[len(WINDOWS_PREFIX) :]))
        except ValueError:
            return False
        return gap <= WINDOWS_TOLERANCE_MINUTES
    return recorded == current


def _alive(pid: str, boot: str) -> bool:
    """Whether the process a SPAWNED entry recorded is still the running link."""
    return pid.isdigit() and _same_boot(boot, _boot_id()) and _pid_alive(int(pid))


def _attempts(entries: list[Entry], link: str) -> tuple[int, str, str]:
    """Launch attempts at `link` since the last FINISH or ASKED, with the newest recorded pid and boot.

    A SPAWNED entry is one attempt. A START that follows a SPAWNED nobody has started yet is that
    same attempt; any other START is an attempt of its own."""
    count, pid, boot, unstarted = 0, "", "", False
    for entry in entries:
        if entry.kind in ("FINISH", "ASKED", "REBUILT"):
            count, pid, boot, unstarted = 0, "", "", False
        elif entry.link == link and entry.kind == "SPAWNED":
            count, pid, boot, unstarted = (
                count + 1,
                entry.fields.get("pid", ""),
                entry.fields.get("boot", ""),
                True,
            )
        elif entry.link == link and unstarted:
            unstarted = False
        elif entry.link == link:
            count += 1
    return count, pid, boot


def decide(entries: list[Entry], ideate_prompt_exists: bool, is_alive: Callable[[str, str], bool]):
    """The one action a lane needs, as (kind, link, extra), or None."""
    if not entries:
        return ("NEXT", "ideate", "") if ideate_prompt_exists else None
    last = entries[-1]
    if last.kind == "REBUILT":
        return ("NEXT", last.link, "")
    if last.kind == "ASKED":
        return ("HELD", last.link, "")
    if last.kind == "FINISH":
        outcome = last.fields.get("outcome")
        if (last.link, outcome) in ENDS or (last.link, None) in ENDS:
            return None
        if (last.link, outcome) == ("deliver", "awaiting-merge"):
            return ("AWAIT-MERGE", "deliver", "")
        return ("NEXT", CHAIN[CHAIN.index(last.link) + 1], "")
    count, pid, boot = _attempts(entries, last.link)
    if is_alive(pid, boot):
        return ("RUNNING", last.link, "")
    if count >= CUT_OFF_LIMIT:
        return ("ASK", last.link, f" cut-off={count}")
    return ("RESUME", last.link, f" cut-off={count}")


def scan(
    lanes_dir: Path,
    is_alive: Callable[[str, str], bool] = _alive,
    batch_size: int | None = None,
    max_parallel: int | None = None,
) -> list[str]:
    """The action lines for every lane under `lanes_dir`."""
    size = None
    if batch_size is not None:
        size = max(1, min(batch_size, max_parallel) if max_parallel is not None else batch_size)
    lines, started = [], 0
    for ledger in sorted(lanes_dir.glob("*/ledger.md")):
        lane = ledger.parent
        try:
            entries = parse(read_exact(ledger))
        except UnicodeDecodeError:
            lines.append(f"{UNREADABLE} {neutralise(lane.name)} {ledger.name} reason=not-utf-8")
            continue
        except OSError as error:
            # the CLASS name only: what the exception says can hold a path or part of the file
            lines.append(f"{UNREADABLE} {neutralise(lane.name)} {ledger.name} reason={type(error).__name__}")
            continue
        action = decide(entries, (lane / "ideate.prompt.md").exists(), is_alive)
        if action is None:
            continue
        kind, link, extra = action
        batch = ""
        if size is not None and kind in ("RESUME", "NEXT"):
            started += 1
            batch = f" batch={(started - 1) // size + 1}"
        lines.append(f"{kind} {neutralise(lane.name)} {link}{extra}{batch}")
    return lines


def main(argv: Sequence[str] | None = None, is_alive: Callable[[str, str], bool] = _alive) -> int:
    parser = argparse.ArgumentParser(description="List what to resume, start or ask about.")
    parser.add_argument("--lanes-dir", type=Path, default=Path(".specify/aididit/lanes"))
    parser.add_argument("--batch-size", type=int)
    parser.add_argument("--max-parallel", type=int)
    parser.add_argument("--boot-id", action="store_true", help="print this machine's boot marker and exit")
    args = parser.parse_args(argv)
    if args.boot_id:
        marker = _boot_id()
        if marker:
            print(marker)
        return 0 if marker else 3
    lines = scan(args.lanes_dir, is_alive, args.batch_size, args.max_parallel)
    for line in lines:
        print(line)
    return 1 if any(line.split(" ", 1)[0] in ACTIONABLE for line in lines) else 0


if __name__ == "__main__":
    sys.exit(main())
