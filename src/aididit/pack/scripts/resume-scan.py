#!/usr/bin/env python3
"""Read every lane's ledger and print what to resume, start or ask about.

Assemble runs this at the start of a run (Phase 0e). It uses only Python's standard library, so it
runs the same on every OS. Usage:

    python .specify/extensions/aididit/scripts/resume-scan.py [--lanes-dir DIR]
        [--batch-size N] [--max-parallel M]

One line per lane that needs attention, in lane-id order:

    RESUME <lane> <link> cut-off=<n> [batch=<k>]   the link started and never finished
    NEXT <lane> <link> [batch=<k>]                 the link before it finished and this one never began
    ASK <lane> <link> cut-off=<n>                  cut off twice in a row: stop and ask the human
    HELD <lane> <link>                             already asked about and not restarted since
    RUNNING <lane> <link>                          its process is still alive: leave it alone
    AWAIT-MERGE <lane> deliver                     Deliver is done and the merge check is the human's

Exit 0 means nothing needs starting or asking. Exit 1 means at least one RESUME, NEXT or ASK line.
A lane that ended prints nothing, and a box nothing interrupted prints no RESUME, NEXT or ASK line
(at most RUNNING, HELD or AWAIT-MERGE lines). It reads only the end of each ledger: a FINISH entry
missing from the middle of a lane whose later links ran is not flagged. The entry lines it reads are
defined in `shared/lane-contract.md` section 3.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple

CHAIN = ("ideate", "draft", "iterate", "deliver", "investigate", "tidy")
KINDS = ("START", "FINISH", "SPAWNED", "ASKED")
ACTIONABLE = ("RESUME", "NEXT", "ASK")
ACTIONS = (*ACTIONABLE, "HELD", "RUNNING", "AWAIT-MERGE")
CUT_OFF_LIMIT = 2
ENTRY = re.compile(rf"^- \S+ ({'|'.join(KINDS)})((?: \S+=\S*)*)(?: .*)?$")
ENDS = {("ideate", "declined"), ("ideate", "discharged"), ("tidy", None)}


class Entry(NamedTuple):
    kind: str
    link: str
    fields: dict[str, str]


def parse(text: str) -> list[Entry]:
    """The entry lines of one ledger; free text and malformed lines are not entries."""
    entries = []
    for line in text.splitlines():
        match = ENTRY.match(line)
        if not match:
            continue
        fields = dict(token.split("=", 1) for token in match.group(2).split())
        if fields.get("link") in CHAIN:
            entries.append(Entry(match.group(1), fields["link"], fields))
    return entries


def _alive(pid: str) -> bool:
    """Whether the process recorded by a SPAWNED entry is still running."""
    if not pid.isdigit():
        return False
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _attempts(entries: list[Entry], link: str) -> tuple[int, str]:
    """Launch attempts at `link` since the last FINISH or ASKED, and the newest recorded pid.

    A SPAWNED entry is one attempt. A START that follows a SPAWNED nobody has started yet is that
    same attempt; any other START is an attempt of its own."""
    count, pid, unstarted = 0, "", False
    for entry in entries:
        if entry.kind in ("FINISH", "ASKED"):
            count, pid, unstarted = 0, "", False
        elif entry.link == link and entry.kind == "SPAWNED":
            count, pid, unstarted = count + 1, entry.fields.get("pid", ""), True
        elif entry.link == link and unstarted:
            unstarted = False
        elif entry.link == link:
            count += 1
    return count, pid


def decide(entries: list[Entry], ideate_prompt_exists: bool, is_alive: Callable[[str], bool]):
    """The one action a lane needs, as (kind, link, extra), or None."""
    if not entries:
        return ("NEXT", "ideate", "") if ideate_prompt_exists else None
    last = entries[-1]
    if last.kind == "ASKED":
        return ("HELD", last.link, "")
    if last.kind == "FINISH":
        outcome = last.fields.get("outcome")
        if (last.link, outcome) in ENDS or (last.link, None) in ENDS:
            return None
        if (last.link, outcome) == ("deliver", "awaiting-merge"):
            return ("AWAIT-MERGE", "deliver", "")
        return ("NEXT", CHAIN[CHAIN.index(last.link) + 1], "")
    count, pid = _attempts(entries, last.link)
    if is_alive(pid):
        return ("RUNNING", last.link, "")
    if count >= CUT_OFF_LIMIT:
        return ("ASK", last.link, f" cut-off={count}")
    return ("RESUME", last.link, f" cut-off={count}")


def scan(
    lanes_dir: Path,
    is_alive: Callable[[str], bool] = _alive,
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
        entries = parse(ledger.read_text(encoding="utf-8"))
        action = decide(entries, (lane / "ideate.prompt.md").exists(), is_alive)
        if action is None:
            continue
        kind, link, extra = action
        batch = ""
        if size is not None and kind in ("RESUME", "NEXT"):
            started += 1
            batch = f" batch={(started - 1) // size + 1}"
        lines.append(f"{kind} {lane.name} {link}{extra}{batch}")
    return lines


def main(argv: Sequence[str] | None = None, is_alive: Callable[[str], bool] = _alive) -> int:
    parser = argparse.ArgumentParser(description="List what to resume, start or ask about.")
    parser.add_argument("--lanes-dir", type=Path, default=Path(".specify/aididit/lanes"))
    parser.add_argument("--batch-size", type=int)
    parser.add_argument("--max-parallel", type=int)
    args = parser.parse_args(argv)
    lines = scan(args.lanes_dir, is_alive, args.batch_size, args.max_parallel)
    for line in lines:
        print(line)
    return 1 if any(line.split(" ", 1)[0] in ACTIONABLE for line in lines) else 0


if __name__ == "__main__":
    sys.exit(main())
