#!/usr/bin/env python3
"""List the stories a lost box left on the remote, and, only when asked, restart their lanes.

When a box is lost, its lane ledgers, prompt files and handoff notes go with it: they are runtime state on
that box. On the replacement the resume scan finds no lane and prints nothing, so a person has to remember
which stories were in flight. Assemble runs this after its resume check (Phase 0f). Uses only Python's
standard library, and runs every command as an argument list, never a shell.

    python .specify/extensions/aididit/scripts/rebuild-lanes.py --default-branch <delivery.default_branch>
        --items <file> [--prs <file>] [--pr-limit 500] [--lanes-dir DIR] [--remote origin] [--repo DIR]
        [--rebuild]

The script is read-only on the remote. `git fetch --prune` updates this clone's own remote-tracking refs and
changes nothing on the remote; no command that could push, delete or rename a remote branch exists in the
script. It writes nothing but the lane folders under `--lanes-dir` (default `.specify/aididit/lanes/`), makes
no commit and runs no `gh`: the facts it cannot read from git come in as files.

  --items  one `<item-ref><TAB><column>` line per board item, written by Assemble from the board adapter.
           A branch whose name starts with an item's lane id (the item ref lower-cased, as for a direct run)
           and a hyphen belongs to that item; the longest match wins. No file: no branch has an item.
  --prs    the host's pull-request list as JSON (`gh pr list --state all --json headRefName,number,state
           --limit 500`, or the same shape from another host). No usable file, or one with as many entries as
           `--pr-limit`, which may have been cut off, means no branch's PR state is known.

One line per remote branch, in branch-name order, after a `READ` line that names the PR file and how many PRs
it held:

    LANE <branch> item=<ref> lane=<id> next=<task> done=<n> total=<m> sha=<sha> [closed-pr=#<n>]
                                  unfinished tasks and no open or merged PR; rebuilt with --rebuild
    REBUILT <branch> lane=<id>    written only with --rebuild, right after its LANE line
    HAS-PR <branch> item=<ref> pr=#<n> state=open|merged     left alone
    PR-UNKNOWN <branch> item=<ref> reason=no-pr-list|list-may-be-cut     left alone
    FINISHED <branch> item=<ref> reason=no-pr     every task is done and no PR exists: listed only
    CRASH <branch>                a `crash/*` branch: listed for a person, never a lane
    KNOWN <branch> lane=<id>      a lane folder already names this branch
    UNPLACED <branch> reason=no-tasks|several-tasks|no-item|item-done|no-task-lines|lane-id-taken
    SKIPPED <branch> call=<git subcommand> [lane=<id>] reason=git-timeout
                                  a git call for this branch did not answer in time: the branch is left alone
                                  and the others go on. `call` is a fixed word (diff, show, rev-parse), never
                                  an argument. A call that no listing can start without ends the run instead:
    STOP git-timeout call=<git subcommand>     (rev-parse, for-each-ref), exit 3, nothing listed or written

A branch name is the remote's, and anyone who can push can choose it: every name printed here (the branch,
the item, the lane) goes through `neutralise` (`push-branch.py`), so a character that hides, forges a line or
passes for a tag shows as `\\xNN`, `\\uNNNN` or `\\UNNNNNNNN`. Only the printing is escaped: git is asked for
the real name.

A branch's tasks.md is the one the branch added or changed against the default branch, not every spec the
default branch carries. `--rebuild` writes, for each LANE, `<lanes-dir>/<lane-id>/ledger.md` (a `REBUILT`
entry saying which branch, at which commit and when, and nothing else: no FINISH, no START) and
`handoff.md`, so the resume scan prints `NEXT <lane> iterate`. The handoff note's `allowed paths:` is empty,
so a later crash stops with `no-areas` until a person fills it in; the last line says so. Assemble creates the
worktree and composes the prompt. Every value written to a ledger passes through `push-branch.py`'s
`safe_field`.

Exit codes (EXIT_MEANINGS): 0 nothing waits for a person, or every lane was rebuilt; 1 a lane is listed and
not rebuilt, its PR state is unknown, its lane id is taken, or a branch was skipped because a git call timed
out; 2 not a repository, or a bad argument; 3 the remote could not be read (the fetch failed, or did not
answer within FETCH_TIMEOUT), or a git call needed before any branch was listed did not answer, and nothing
was listed or written. A git call that times out never ends the run with a traceback.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path


def _load(name: str):
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(f"aididit.pack.scripts.{name.replace('-', '_')}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


aside = _load("set-aside")  # the ledger writer, the lane-id rule and the handoff reader this script shares
point = _load("resume-point")  # the tasks.md reader
safe_field = aside.safe_field
_push_branch = _load("push-branch")
neutralise = _push_branch.neutralise  # what is PRINTED from a remote's text; git gets the real name
split_lines = _push_branch.split_lines  # a line ends at a line feed (or CRLF) and nowhere else
read_exact = _push_branch.read_exact

TASKS_PATH = re.compile(r"^specs/[^/]+/tasks\.md$")
LEDGER_BRANCH = re.compile(r"\bbranch=(\S+)")
DEFAULT_PR_LIMIT = 500
GIT_TIMEOUT = 60.0
FETCH_TIMEOUT = 180.0
# The git subcommands this script runs: the only words a timeout report may name (never an argument).
GIT_CALLS = ("rev-parse", "fetch", "for-each-ref", "diff", "show")
EXIT_MEANINGS = {
    0: "nothing waits for a person, or every lane was rebuilt",
    1: "a lane is listed and not rebuilt, its PR state is unknown, its lane id is taken, or a branch was"
    " skipped because a git call timed out",
    2: "not a git repository, or a bad argument",
    3: "the remote could not be read, or a git call needed before any branch was listed did not answer:"
    " nothing was listed or written",
}
NOTE = (
    "NOTE a rebuilt lane has no allowed paths: fill them in its handoff.md,"
    " or a later crash stops with no-areas"
)


def lane_id(ref: str) -> str:
    """The lane id a direct run uses for an item ref: lower-cased, `[a-z0-9-]` only, hyphens collapsed."""
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "-", ref.lower())).strip("-")


def _git_env() -> dict[str, str]:
    return {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}


class GitTimedOut(Exception):
    """A git call did not answer within its timeout. `call` is the subcommand (one of GIT_CALLS), `lane` the
    lane id the caller knew when it happened, or empty. It carries no argument and no output."""

    def __init__(self, call: str):
        super().__init__(call)
        self.call = call
        self.lane = ""


def _git(run, repo: Path, *args: str, timeout: float = GIT_TIMEOUT, exact: bool = False):
    """Run git. `exact` reads the output as bytes and decodes it here: a text-mode read turns a lone CR into a
    line feed, and a file of a remote branch must be read as it was committed. A call that does not answer
    within its timeout raises GitTimedOut, which `main` reports; it never leaves as `TimeoutExpired`."""
    try:
        if exact:
            done = run(["git", *args], cwd=repo, capture_output=True, env=_git_env(), timeout=timeout)
            return subprocess.CompletedProcess(
                done.args, done.returncode, done.stdout.decode("utf-8", errors="replace"), done.stderr
            )
        return run(
            ["git", *args],
            cwd=repo,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env=_git_env(),
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise GitTimedOut(args[0]) from None


def read_items(path: Path | None) -> list[tuple[str, str]]:
    """(item ref, column) pairs, longest ref first so a longer id is matched before a shorter prefix of it."""
    if path is None or not path.is_file():
        return []
    items = []
    for line in split_lines(read_exact(path)):
        ref, _, column = line.partition("\t")
        if ref.strip():
            items.append((ref.strip(), column.strip()))
    return sorted(items, key=lambda item: -len(item[0]))


def match_item(branch: str, items: list[tuple[str, str]]) -> tuple[str, str] | None:
    for ref, column in items:
        key = lane_id(ref)
        if key and branch.lower().startswith(key + "-"):
            return ref, column
    return None


def read_prs(path: Path | None, limit: int) -> tuple[dict[str, list[dict]] | None, str, str]:
    """(PRs by branch, the READ line, why not). None for the PRs when no branch's PR state can be trusted."""
    if path is None:
        return None, "", "no-pr-list"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, f"READ prs={path.name} unreadable=yes", "no-pr-list"
    if not isinstance(data, list):
        return None, f"READ prs={path.name} unreadable=yes", "no-pr-list"
    cut = len(data) >= limit
    line = f"READ prs={path.name} count={len(data)} limit={limit} truncated={'yes' if cut else 'no'}"
    if cut:
        return None, line, "list-may-be-cut"
    by_branch: dict[str, list[dict]] = {}
    for entry in data:
        if isinstance(entry, dict) and isinstance(entry.get("headRefName"), str):
            by_branch.setdefault(entry["headRefName"], []).append(entry)
    return by_branch, line, ""


def _pr_number(pr: dict) -> int:
    number = pr.get("number")
    return number if isinstance(number, int) else 0


def known_lanes(lanes_dir: Path) -> dict[str, str]:
    """branch -> lane id for every lane folder whose handoff note, or ledger, names a branch."""
    known: dict[str, str] = {}
    for folder in sorted(lanes_dir.glob("*/")) if lanes_dir.is_dir() else []:
        handoff, ledger = folder / "handoff.md", folder / "ledger.md"
        if handoff.is_file():
            found = aside.BRANCH_LINE.search(read_exact(handoff))
            if found:
                known.setdefault(found.group(1), folder.name)
        if ledger.is_file():
            for name in LEDGER_BRANCH.findall(read_exact(ledger)):
                known.setdefault(name, folder.name)
    return known


def _branches(run, repo: Path, remote: str, default: str) -> list[str]:
    prefix = f"refs/remotes/{remote}/"
    out = _git(run, repo, "for-each-ref", "--format=%(refname)", prefix).stdout
    # split on the newline only: `splitlines` also ends a line at U+2028 and others that a ref name may hold
    names = [line[len(prefix) :] for line in out.split("\n") if line.startswith(prefix)]
    return sorted(name for name in names if name not in ("HEAD", default))


def _tasks_file(run, repo: Path, remote: str, default: str, branch: str) -> list[str]:
    """The tasks.md files the branch added or changed since it left the default branch (the merge base)."""
    out = _git(
        run,
        repo,
        "diff",
        "--name-only",
        "--diff-filter=AM",
        f"{remote}/{default}...{remote}/{branch}",
        "--",
        "specs",
    ).stdout
    return [path for path in split_lines(out) if TASKS_PATH.match(path)]


def _blocking(prs: list[dict]) -> dict | None:
    """The newest open or merged PR among a branch's PRs."""
    blocking = [pr for pr in prs if str(pr.get("state", "")).upper() in ("OPEN", "MERGED")]
    return max(blocking, key=_pr_number) if blocking else None


def _closed(prs: list[dict]) -> dict | None:
    closed = [pr for pr in prs if str(pr.get("state", "")).upper() == "CLOSED"]
    return max(closed, key=_pr_number) if closed else None


def _handoff(
    lane: str, ref: str, branch: str, sha: str, spec_dir: str, done: int, total: int, task: str, stamp: str
):
    fields = {key: safe_field(value) for key, value in locals().items() if isinstance(value, str)}
    return (
        f"# Handoff: lane {fields['lane']}, draft -> iterate (rebuilt)\n"
        f"as at: {fields['stamp']} / {fields['sha']}\n\n"
        "## Lane\n"
        f"- item: {fields['ref']}\n"
        f"- next command: Iterate, with lane:{fields['lane']} item:{fields['ref']}"
        " (Assemble composes the prompt)\n"
        f"- worktree: unset   branch: {fields['branch']}\n"
        f"- spec dir: {fields['spec_dir']}/   reserved ADR: none\n"
        "- allowed paths: <none>\n"
        "- run: rebuilt from the remote branch; runner and merge mode from the config\n"
        "- report to: ledger.md\n\n"
        "## Done in draft\n"
        f"- rebuilt from the remote branch {fields['branch']} at {fields['sha']}; the earlier handoff notes,"
        " prompts and ledger were lost with the box\n\n"
        "## Measured state\n"
        f"- tasks: {done} of {total} marked [X] on the branch, {fields['task']} is next;"
        " nothing else was measured\n\n"
        "## First actions for iterate\n"
        "- Iterate's Step 0 switches to the branch and reads the boxes\n"
        "- allowed paths are empty: fill them in before relying on a set-aside after a crash\n"
    )


def write_lane(
    lanes_dir: Path, now: datetime, lane: str, ref: str, branch: str, sha: str, spec_dir: str, state
):
    done, total, task = state
    folder = lanes_dir / lane
    folder.mkdir(parents=True)
    ledger = folder / "ledger.md"
    ledger.write_text(f"# Ledger: lane {safe_field(lane)}\n\n", encoding="utf-8")
    fields = {"link": "iterate", "lane": lane, "branch": branch, "item": ref, "sha": sha}
    fields |= {"next": task, "done": done, "total": total, "from": "origin"}
    aside._append(ledger, now, "REBUILT", fields)
    stamp = now.astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")
    (folder / "handoff.md").write_text(
        _handoff(lane, ref, branch, sha, spec_dir, done, total, task, stamp), encoding="utf-8"
    )


def _classify(run, args, branch: str, ctx: dict) -> tuple[str, dict]:
    """(kind, details) for one remote branch."""
    if branch.startswith("crash/"):
        return "CRASH", {}
    held = ctx["known"].get(branch) or ctx["known"].get(safe_field(branch))
    if held:
        return "KNOWN", {"lane": held}
    files = _tasks_file(run, args.repo, args.remote, args.default_branch, branch)
    if not files:
        return "UNPLACED", {"reason": "no-tasks"}
    if len(files) > 1:
        return "UNPLACED", {"reason": "several-tasks"}
    item = match_item(branch, ctx["items"])
    if item is None:
        return "UNPLACED", {"reason": "no-item"}
    ref, column = item
    if column.lower() == "done":
        return "UNPLACED", {"reason": "item-done"}
    try:
        text = _git(run, args.repo, "show", f"{args.remote}/{branch}:{files[0]}", exact=True).stdout
    except GitTimedOut as error:
        error.lane = lane_id(ref)
        raise
    if not point.parse(text):
        return "UNPLACED", {"reason": "no-task-lines"}
    kind, task, done, total = point.next_task(text)
    details = {"ref": ref, "done": done, "total": total, "task": task, "spec": files[0].rsplit("/", 1)[0]}
    if ctx["prs"] is None:
        return "PR-UNKNOWN", {**details, "reason": ctx["why"]}
    prs = ctx["prs"].get(branch, [])
    blocking = _blocking(prs)
    if blocking is not None:
        return "HAS-PR", {**details, "pr": _pr_number(blocking), "state": str(blocking["state"]).lower()}
    if kind == "DONE":
        return "FINISHED", {**details, "reason": "no-pr"}
    lane = lane_id(ref)
    if not aside.LANE_ID.match(lane) or (args.lanes_dir / lane).exists():
        return "UNPLACED", {"reason": "lane-id-taken"}
    closed = _closed(prs)
    return "LANE", {**details, "lane": lane, "closed": _pr_number(closed) if closed else None}


def _describe(kind: str, branch: str, d: dict, sha: str) -> str:
    shown = neutralise(branch)
    if kind == "LANE":
        line = f"LANE {shown} item={neutralise(d['ref'])} lane={neutralise(d['lane'])}"
        line += f" next={neutralise(d['task'])} done={d['done']} total={d['total']} sha={sha}"
        return line + (f" closed-pr=#{d['closed']}" if d["closed"] else "")
    if kind == "HAS-PR":
        return f"HAS-PR {shown} item={neutralise(d['ref'])} pr=#{d['pr']} state={d['state']}"
    if kind in ("PR-UNKNOWN", "FINISHED"):
        return f"{kind} {shown} item={neutralise(d['ref'])} reason={d['reason']}"
    if kind == "KNOWN":
        return f"KNOWN {shown} lane={neutralise(d['lane'])}"
    if kind == "UNPLACED":
        return f"UNPLACED {shown} reason={d['reason']}"
    return f"CRASH {shown}"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="List the stories a lost box left on the remote.")
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--default-branch", required=True)
    parser.add_argument("--lanes-dir", type=Path, default=Path(".specify/aididit/lanes"))
    parser.add_argument("--items", type=Path)
    parser.add_argument("--prs", type=Path)
    parser.add_argument("--pr-limit", type=int, default=DEFAULT_PR_LIMIT)
    parser.add_argument("--rebuild", action="store_true")
    return parser


def _skipped(branch: str, error: GitTimedOut) -> str:
    """The line for a branch left alone because one of its git calls did not answer."""
    lane = f" lane={neutralise(error.lane)}" if error.lane else ""
    return f"SKIPPED {neutralise(branch)} call={error.call}{lane} reason=git-timeout"


def main(
    argv: Sequence[str] | None = None,
    run: Callable = subprocess.run,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    args = _parser().parse_args(argv)
    try:
        return _main(args, run, now)
    except GitTimedOut as error:  # a call the run needs before any branch is listed: stop, never a traceback
        print(f"STOP git-timeout call={error.call}")
        return 3


def _main(args: argparse.Namespace, run: Callable, now: Callable[[], datetime]) -> int:
    if _git(run, args.repo, "rev-parse", "--git-dir").returncode != 0:
        print(f"rebuild-lanes: not a git repository: {args.repo}", file=sys.stderr)
        return 2
    try:
        fetched = _git(run, args.repo, "fetch", "--prune", args.remote, timeout=FETCH_TIMEOUT).returncode == 0
    except GitTimedOut:
        fetched = False  # a fetch that does not answer is an unreachable remote, not a crash
    if not fetched:
        print("STOP remote-unreachable")
        return 3
    default_ref = f"refs/remotes/{args.remote}/{args.default_branch}"
    if _git(run, args.repo, "rev-parse", "--verify", "-q", default_ref).returncode != 0:
        print(f"rebuild-lanes: no such branch on {args.remote}: {args.default_branch}", file=sys.stderr)
        return 2
    prs, read_line, why = read_prs(args.prs, args.pr_limit)
    ctx = {"items": read_items(args.items), "prs": prs, "why": why, "known": known_lanes(args.lanes_dir)}
    if read_line:
        print(read_line)
    waiting, lanes_listed = False, False
    when = now()
    for branch in _branches(run, args.repo, args.remote, args.default_branch):
        details: dict = {}
        try:
            kind, details = _classify(run, args, branch, ctx)
            sha = _git(
                run, args.repo, "rev-parse", "--short=7", f"refs/remotes/{args.remote}/{branch}"
            ).stdout.strip()
        except GitTimedOut as error:  # this branch is left alone; the others are still listed
            error.lane = error.lane or details.get("lane", "")
            print(_skipped(branch, error))
            waiting = True
            continue
        print(_describe(kind, branch, details, sha))
        if kind == "LANE" and args.rebuild:
            lanes_listed = True
            state = (details["done"], details["total"], details["task"])
            write_lane(
                args.lanes_dir, when, details["lane"], details["ref"], branch, sha, details["spec"], state
            )
            print(f"REBUILT {neutralise(branch)} lane={neutralise(details['lane'])}")
        else:
            lanes_listed |= kind == "LANE"
            waiting |= kind in ("LANE", "PR-UNKNOWN") or details.get("reason") == "lane-id-taken"
    if lanes_listed:
        print(NOTE)
    return 1 if waiting else 0


if __name__ == "__main__":
    sys.exit(main())
