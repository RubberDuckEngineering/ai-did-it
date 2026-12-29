#!/usr/bin/env python3
"""Name the first unfinished task in a tasks.md, so a fresh machine can pick a story up.

Iterate marks a task `[X]` in the same commit that finishes it, and pushes after every commit, so the
checkboxes on the remote branch say how far the story got. Uses only Python's standard library.

    python .specify/extensions/aididit/scripts/resume-point.py --tasks specs/<feature>/tasks.md

Prints `NEXT <id> done=<n> total=<m>` and exits 0 when a task is left, `DONE done=<n> total=<m>` and
exits 1 when every task is done, and exits 2 with a message on stderr when the file is missing or has
no task lines. A task line is `- [ ] T<digits> ...` or `- [X] T<digits> ...`; the Definition-of-Done
boxes at the end of tasks.md carry no task id, so they are not tasks. Tasks are taken in file order.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path

TASK = re.compile(r"^- \[([ xX])\] (T\d+)\b")


def parse(text: str) -> list[tuple[str, bool]]:
    """The tasks in file order as (id, done). A line ends at a line feed (a CRLF loses its CR) and nowhere
    else: tasks.md is what a fresh machine resumes from, so a task line that holds another line break, which
    a viewer may draw as a new line, stays one line and cannot forge a box after it."""
    tasks = []
    for line in (part.removesuffix("\r") for part in text.split("\n")):
        match = TASK.match(line)
        if match:
            tasks.append((match.group(2), match.group(1) != " "))
    return tasks


def next_task(text: str) -> tuple[str, str, int, int]:
    """("NEXT", id, done, total) for the first unfinished task, or ("DONE", "", done, total)."""
    tasks = parse(text)
    done = sum(1 for _, finished in tasks if finished)
    first = next((task for task, finished in tasks if not finished), None)
    return ("DONE", "", done, len(tasks)) if first is None else ("NEXT", first, done, len(tasks))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Name the first unfinished task in a tasks.md.")
    parser.add_argument("--tasks", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.tasks.is_file():
        print(f"resume-point: no such file: {args.tasks}", file=sys.stderr)
        return 2
    text = args.tasks.read_bytes().decode(
        "utf-8"
    )  # as written: read_text would turn a lone CR into a line feed
    if not parse(text):
        print(f"resume-point: no task lines in {args.tasks}", file=sys.stderr)
        return 2
    kind, task, done, total = next_task(text)
    if kind == "NEXT":
        print(f"NEXT {task} done={done} total={total}")
        return 0
    print(f"DONE done={done} total={total}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
