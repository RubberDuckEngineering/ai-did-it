#!/usr/bin/env python3
"""Set a crashed link's unsaved changes aside on a branch, and save that branch off the machine.

Assemble runs this for every `RESUME` line of the resume scan, before it relaunches the link. A link that
was cut off can leave half-written files in its worktree. Until now any such file stopped the lane for a
human. This script moves them out of the way without losing any of them. Uses only Python's standard
library and runs every command as an argument list, never a shell.

    python .specify/extensions/aididit/scripts/set-aside.py --lane <lane-id> --repo <lane worktree>
        --ledger .specify/aididit/lanes/<lane-id>/ledger.md [--handoff FILE] [--kickoff FILE] [--branch NAME]
        [--board PATH] [--remote origin] [--config FILE]
    python .specify/extensions/aididit/scripts/set-aside.py ... --push-pending
    python .specify/extensions/aididit/scripts/set-aside.py ... --report

What the default mode does, in order. Everything before step 6 moves nothing; any problem is a stop:

  1. Reads the changes git sees (`git status --porcelain=v1 -z --untracked-files=all`; ignored files are
     never listed, so never touched). The board and `.specify/aididit/lanes/` are runtime state: they
     are neither leftovers nor a reason to stop. No other change: prints `CLEAN`, exit 0.
  2. Checks that a crash is on record: the resume scan's own reading of the ledger says `RESUME`. A dirty
     tree with no crash on record is the old stop (`no-crash`). A link cut off twice (`cut-off-twice`) or
     still running (`link-running`) is also left alone. Each of these stops lists the changed paths, one
     `  <path> (<git status code>)` line each and the old name of a rename: names and codes, never contents.
     A name a worker, a remote or git chose is shown escaped (every character that hides, forges a line or
     passes for a tag prints as `\\xNN`, `\\uNNNN` or `\\UNNNNNNNN`), here and wherever this script prints a
     path or a branch; git is still given the real name. A ledger line's `key=value` fields are read only
     from its start, up to the first word that is not one.
  3. Checks nothing is half-done in git: a merge, rebase, cherry-pick, revert or bisect in progress
     (`operation-in-progress`), a stale `index.lock` (`index-lock`), a detached HEAD (`detached-head`),
     no known lane branch (`no-branch`), or a different branch from the handoff's (`branch-mismatch`).
  4. Reads the lane's allowed areas from the handoff note's `allowed paths:` line, else the kickoff's
     `Allowed paths:` line (`shared/lane-contract.md`). None given: everything is outside (`no-areas`).
  5. Classifies every changed path. One path outside the areas, a symlink, a path that resolves outside
     the repository, a submodule, or a nested repository stops everything (`outside-areas`, with the
     paths and why listed): nothing is moved, not even the paths inside. A crash branch name that
     already exists is `branch-exists`.
  6. Moves: `git switch -c crash/<lane>/<utc>`, adds exactly the classified files by explicit path,
     commits them without running hooks, appends `SETASIDE ... sha=<sha>` to the ledger, and switches
     back to the lane's branch, which leaves its tree clean. There is no `git clean`, `reset`, `stash`
     or `checkout`: the files are committed before anything leaves the tree, and a failure at any step
     leaves the data in the tree or on the crash branch.
  7. Pushes the crash branch only through `push-branch.py` and its gates, from a temporary worktree of
     the crash branch, with `--base` set to the lane's HEAD so a gate sees only the leftover commit.

`--push-pending` pushes every crash branch the ledger records as set aside and not yet pushed (Iterate
runs it after its per-task push). `--report` lists them, read-only, for the lane report.

Exit codes (EXIT_MEANINGS): 0 clean, or set aside (pushed, or the remote was unreachable and the branch is
pending); 2 not a repository or a bad argument; 3 stop and ask, nothing moved (or, for `switch-failed`,
the leftovers are committed on the crash branch and the ledger says where); 4 hard halt: the leftovers are
committed on a local crash branch and the push was refused by a gate (or no gate is configured), so the
lane stops. Standard output lines: `CLEAN`; `STOP <reason>` then one `  <path> (<why>)` line per path;
`SETASIDE branch= sha= base= files= pushed=yes|pending|no`; `PUSHED|PENDING|BLOCKED|MISSING <branch>`;
`CRASHBRANCH <branch> sha=<sha> pushed=yes|no`.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

LANE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
BRANCH_LINE = re.compile(r"^[ \t]*[-*]?[ \t]*worktree:.*?\bbranch:[ \t]*(\S+)", re.MULTILINE)
LEDGER_ENTRY = re.compile(r"^- \S+ (?P<kind>SETASIDE|PUSHED) (?P<rest>.*)$")
# One `key=value` field of a ledger entry (the contract: fields hold no spaces, free text may follow them).
FIELD = re.compile(r"([A-Za-z0-9_]+)=([^ ]+)")
RUNTIME_DIR = ".specify/aididit/lanes/"
DEFAULT_BOARD = ".specify/aididit/board.md"
CONFIG_FILE = ".specify/extensions/aididit/aididit-config.yml"
GIT_TIMEOUT = 30.0
WRITE_TIMEOUT = 300.0
OPERATIONS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG", "rebase-merge", "rebase-apply")
EXIT_MEANINGS = {
    0: "clean, or set aside (pushed, or pending because the remote was unreachable)",
    2: "not a git repository, or a bad argument",
    3: "stop and ask: nothing was moved, or the leftovers are committed on the crash branch (switch-failed)",
    4: "hard halt: set aside on a local crash branch; a gate refused the push, or no gate is configured",
}
PUSH_SCRIPT = Path(__file__).with_name("push-branch.py")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"aididit.pack.scripts.{name.replace('-', '_')}", Path(__file__).with_name(f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scan = _load("resume-scan")
_push_branch = _load("push-branch")
safe_field = _push_branch.safe_field  # one function for every script that writes a ledger line
split_lines = _push_branch.split_lines  # a ledger line ends at a line feed (or CRLF) and nowhere else
read_exact = _push_branch.read_exact
neutralise = _push_branch.neutralise  # what is PRINTED of a name someone else chose; git gets the real name


def entry_fields(rest: str) -> dict[str, str]:
    """The `key=value` fields at the start of a ledger entry's text after its kind. They end at the first
    word that is not one: what follows is free text, and a `branch=...` in it is not a field."""
    fields: dict[str, str] = {}
    for word in rest.split(" "):
        found = FIELD.fullmatch(word)
        if found is None:
            break
        fields[found.group(1)] = found.group(2)
    return fields


PLACEHOLDER = re.compile(r"^[<{]|^none$", re.IGNORECASE)
HANDOFF_LINE = re.compile(r"^[ \t]*[-*]?[ \t]*allowed paths:[ \t]*(.*)$", re.IGNORECASE | re.MULTILINE)
KICKOFF_LINE = re.compile(r"^Allowed paths:[ \t]*(.*)$", re.MULTILINE)
DRIVE = re.compile(r"^[A-Za-z]:")


def parse_areas(value: str) -> list[str]:
    """The globs in an `allowed paths` value: separated by commas or whitespace, quotes and backticks
    stripped, placeholders (`<globs>`, `{ALLOWED_PATHS}`, `none`) dropped, repeats dropped."""
    found: list[str] = []
    for token in re.split(r"[,\s]+", value):
        token = token.strip("`'\"")
        if token and not PLACEHOLDER.search(token) and token not in found:
            found.append(token)
    return found


def areas_from_handoff(text: str) -> list[str] | None:
    """The handoff note's `allowed paths:` globs; None when the note has no such line."""
    line = HANDOFF_LINE.search(text)
    return None if line is None else parse_areas(line.group(1))


def areas_from_kickoff(text: str) -> list[str] | None:
    """The kickoff prompt's `Allowed paths:` globs; None when it has no such line."""
    line = KICKOFF_LINE.search(text)
    return None if line is None else parse_areas(line.group(1))


def _unsafe(text: str) -> bool:
    """Absolute, drive-lettered, backslashed, empty, or with an empty, `.` or `..` segment."""
    if not text or text.startswith(("/", "\\")) or "\\" in text or DRIVE.match(text):
        return True
    return any(part in ("", ".", "..") for part in text.split("/"))


def normalise(path: str) -> str | None:
    """A repo-relative POSIX path as given, or None when it is not one."""
    return None if _unsafe(path) else path


def _segment(glob: str, name: str) -> bool:
    pattern = re.sub(r"\*+", "\0", glob)
    regex = "".join(
        "[^/]*" if part == "\0" else "[^/]" if part == "?" else re.escape(part)
        for part in re.split(r"(\0|\?)", pattern)
        if part
    )
    return re.fullmatch(regex, name) is not None


def _walk(globs: list[str], names: list[str]) -> bool:
    if not globs:
        return not names
    head, rest = globs[0], globs[1:]
    if head == "**":
        if not rest:
            return bool(names)
        return any(_walk(rest, names[skip:]) for skip in range(len(names) + 1))
    return bool(names) and _segment(head, names[0]) and _walk(rest, names[1:])


def matches(path: str, glob: str) -> bool:
    """Whether a repo-relative path matches one glob. Case counts. `**` is any number of directories
    (as a whole segment), `*` any characters within one name, `?` one character within a name, and a
    trailing `/` the whole subtree. A glob with no wildcard matches only that exact path."""
    path = normalise(path)
    if path is None:
        return False
    body = glob[:-1] if glob.endswith("/") else glob
    if _unsafe(body):
        return False
    segments = body.split("/") + (["**"] if glob.endswith("/") else [])
    return _walk(segments, path.split("/"))


def inside(path: str, areas: list[str]) -> bool:
    """Whether a path is inside the lane's allowed areas."""
    return any(matches(path, glob) for glob in areas)


class Change(NamedTuple):
    status: str
    path: str
    orig: str | None


class Stop(Exception):
    """Stop and ask. `details` are the `  <path> (<why>)` lines printed under the reason."""

    def __init__(self, reason: str, details: Sequence[str] = ()):
        super().__init__(reason)
        self.reason, self.details = reason, list(details)


def _text(value) -> str:
    """Git's output as text: bytes are decoded as UTF-8 with an invalid byte kept as a lone surrogate (so a
    name that is not UTF-8 survives a round trip to git), and no line ending is translated."""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="surrogateescape")
    return value or ""


def _git(run, repo: Path, *args: str, timeout: float = GIT_TIMEOUT, input: str | None = None):
    """Run git. The output is read as bytes: a text-mode read would turn a lone CR in a file name into a line
    feed, and the standard input is encoded the same way, so a name reaches git as the bytes it has."""
    try:
        done = run(
            ["git", *args],
            cwd=repo,
            capture_output=True,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"},
            timeout=timeout,
            input=None if input is None else input.encode("utf-8", errors="surrogateescape"),
        )
    except subprocess.TimeoutExpired:
        raise Stop("git-timeout", [f"  git {args[0]} did not answer in {timeout:g} s"]) from None
    return subprocess.CompletedProcess(done.args, done.returncode, _text(done.stdout), _text(done.stderr))


def read_changes(run, repo: Path) -> list[Change]:
    """The changes git sees in a worktree: tracked and untracked, never ignored."""
    out = _git(run, repo, "status", "--porcelain=v1", "-z", "--untracked-files=all").stdout
    tokens, changes, at = out.split("\0"), [], 0
    while at < len(tokens):
        token = tokens[at]
        at += 1
        if len(token) < 4:
            continue
        orig = None
        if "R" in token[:2] or "C" in token[:2]:
            orig, at = tokens[at], at + 1
        changes.append(Change(token[:2], token[3:], orig))
    return changes


def _is_runtime(path: str, board: str) -> bool:
    return path == board or path.startswith(RUNTIME_DIR)


def _leftovers(changes: list[Change], board: str) -> list[Change]:
    return [
        c
        for c in changes
        if not (_is_runtime(c.path, board) and (c.orig is None or _is_runtime(c.orig, board)))
    ]


def _staged_away(changes: list[Change]) -> set[str]:
    """Paths already removed from the index (a staged deletion, the old name of a staged rename): there
    is nothing left to `git add` for them, but the commit still has to record their removal."""
    gone = {c.path for c in changes if c.status[0] == "D"}
    return gone | {c.orig for c in changes if c.orig is not None and c.status[0] == "R"}


def _describe(changes: list[Change]) -> list[str]:
    """One `  <path> (<status>)` line per changed path, and per old name of a rename. Names and git's
    status codes only: nothing here ever reads a file."""
    lines = []
    for change in changes:
        code = change.status.strip() or change.status
        lines.append(f"  {neutralise(change.path)} ({code})")
        if change.orig is not None:
            lines.append(f"  {neutralise(change.orig)} ({code}, the old name)")
    return lines


def _paths(changes: list[Change]) -> list[str]:
    seen: list[str] = []
    for change in changes:
        for path in (change.path, change.orig):
            if path is not None and path not in seen:
                seen.append(path)
    return seen


def _modes(run, repo: Path, paths: list[str]) -> dict[str, str]:
    """The git file mode of each tracked path: the index first, then HEAD for a path removed from it."""
    modes: dict[str, str] = {}
    for start in range(0, len(paths), 100):
        chunk = paths[start : start + 100]
        listed = _git(run, repo, "--literal-pathspecs", "ls-files", "-s", "-z", "--", *chunk).stdout
        for entry in filter(None, listed.split("\0")):
            meta, _, name = entry.partition("\t")
            modes.setdefault(name, meta.split(" ", 1)[0])
        tree = _git(run, repo, "--literal-pathspecs", "ls-tree", "-z", "HEAD", "--", *chunk).stdout
        for entry in filter(None, tree.split("\0")):
            meta, _, name = entry.partition("\t")
            modes.setdefault(name, meta.split(" ", 1)[0])
    return modes


def _outside_reason(root: Path, path: str, areas: list[str], modes: dict[str, str]) -> str | None:
    """Why a path is not a plain leftover inside the areas, or None when it is one."""
    if path.endswith("/"):
        return "nested-repository"
    if normalise(path) is None:
        return "unsafe-path"
    full = root
    for part in path.split("/"):
        full = full / part
        if full.is_symlink():
            return "symlink"
    if modes.get(path) == "120000":
        return "symlink"
    if modes.get(path) == "160000":
        return "submodule"
    try:
        Path(os.path.realpath(full)).relative_to(root)
    except ValueError:
        return "outside-repository"
    if not areas:
        return "no-areas"
    return None if inside(path, areas) else "outside-areas"


def classify(run, repo: Path, changes: list[Change], areas: list[str]) -> list[tuple[str, str]]:
    """The (path, why) of every changed path that is not a plain leftover inside the areas."""
    paths = _paths(changes)
    modes = _modes(run, repo, paths)
    root = Path(os.path.realpath(repo))
    found = [(path, _outside_reason(root, path, areas, modes)) for path in paths]
    return [(path, why) for path, why in found if why]


def _stamp(now: datetime) -> str:
    return now.astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")


def _append(ledger: Path, now: datetime, kind: str, fields: dict[str, object]) -> None:
    """One ledger line. Every value is reduced to a safe field first (`push-branch.py`'s `safe_field`), so a
    value that came from outside, such as a branch name, can never add a field or a line."""
    pairs = " ".join(f"{key}={safe_field(str(value)) or '_'}" for key, value in fields.items())
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(f"- {_stamp(now)} {kind} {pairs}\n")


def _crash_state(ledger: Path) -> tuple[str, str]:
    """(state, link): `crash` for a cut-off link, `twice`, `running`, or `none`."""
    text = read_exact(ledger) if ledger.is_file() else ""
    action = scan.decide(scan.parse(text), False, scan._alive)
    kind, link = (action[0], action[1]) if action else ("", "none")
    return {"RESUME": "crash", "ASK": "twice", "RUNNING": "running"}.get(kind, "none"), link


def _check_git_state(run, repo: Path, expected: str | None) -> str:
    """Nothing half-done in git, and HEAD on the lane's own branch. Returns that branch."""
    gitdir = Path(_git(run, repo, "rev-parse", "--absolute-git-dir").stdout.strip())
    if any((gitdir / marker).exists() for marker in OPERATIONS):
        raise Stop("operation-in-progress")
    if (gitdir / "index.lock").exists():
        raise Stop("index-lock")
    current = _git(run, repo, "symbolic-ref", "--short", "-q", "HEAD")
    if current.returncode != 0:
        raise Stop("detached-head")
    if not expected:
        raise Stop("no-branch")
    if current.stdout.strip() != expected or expected.startswith(("-", "+")) or ":" in expected:
        raise Stop(
            "branch-mismatch",
            [f"  HEAD is {neutralise(current.stdout.strip())}, the lane's branch is {neutralise(expected)}"],
        )
    return expected


def _areas(handoff: Path, kickoff: Path) -> list[str]:
    for source, reader in ((handoff, areas_from_handoff), (kickoff, areas_from_kickoff)):
        found = reader(read_exact(source)) if source.is_file() else None
        if found:
            return found
    return []


def _expected_branch(args, handoff: Path) -> str | None:
    if args.branch:
        return args.branch
    found = BRANCH_LINE.search(read_exact(handoff)) if handoff.is_file() else None
    return found.group(1) if found else None


def _branch_exists(run, repo: Path, remote: str, name: str) -> bool:
    for ref in (f"refs/heads/{name}", f"refs/remotes/{remote}/{name}"):
        if _git(run, repo, "show-ref", "--verify", "-q", ref).returncode == 0:
            return True
    return False


def _move(
    run, repo: Path, lane: str, link: str, lane_branch: str, crash: str, files: list[str], gone: set[str]
) -> str:
    """Commit the files on the crash branch and come back. Returns the commit's SHA. Never loses data:
    every failure leaves the files in the tree or in the commit."""
    if _git(run, repo, "switch", "-c", crash).returncode != 0:
        raise Stop("branch-failed")
    names = "\0".join(files) + "\0"
    to_add = [path for path in files if path not in gone]
    message = f"chore(crash): set aside the unsaved changes of {link} in lane {lane}"
    add = ["--literal-pathspecs", "add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul"]
    commit = ["--literal-pathspecs", "commit", "-q", "--no-verify", "-m", message]
    commit += ["--pathspec-from-file=-", "--pathspec-file-nul"]
    done = (
        not to_add
        or _git(run, repo, *add, timeout=WRITE_TIMEOUT, input="\0".join(to_add) + "\0").returncode == 0
    ) and _git(run, repo, *commit, timeout=WRITE_TIMEOUT, input=names).returncode == 0
    if not done:
        _git(run, repo, "switch", lane_branch)
        _git(run, repo, "branch", "-d", crash)
        raise Stop("commit-failed", ["  nothing was lost: the files are still in the tree"])
    return _git(run, repo, "rev-parse", "HEAD").stdout.strip()


def _pending(ledger: Path) -> list[dict[str, str]]:
    """The set-aside branches the ledger records as not yet pushed, oldest first."""
    text = read_exact(ledger) if ledger.is_file() else ""
    sets: dict[str, dict[str, str]] = {}
    for line in split_lines(text):
        match = LEDGER_ENTRY.match(line)
        if not match:
            continue
        fields = entry_fields(match.group("rest"))
        branch = fields.get("branch", "")
        if match.group("kind") == "SETASIDE":
            sets[branch] = {"branch": branch, "sha": fields.get("sha", ""), "base": fields.get("base", "")}
        else:
            sets.pop(branch, None)
    return [entry for entry in sets.values() if entry["branch"].startswith("crash/")]


def _all_set_aside(ledger: Path) -> list[tuple[dict[str, str], bool]]:
    text = read_exact(ledger) if ledger.is_file() else ""
    waiting = {entry["branch"] for entry in _pending(ledger)}
    seen: dict[str, dict[str, str]] = {}
    for line in split_lines(text):
        match = LEDGER_ENTRY.match(line)
        if match and match.group("kind") == "SETASIDE":
            fields = entry_fields(match.group("rest"))
            seen[fields.get("branch", "")] = {
                "branch": fields.get("branch", ""),
                "sha": fields.get("sha", ""),
            }
    return [(entry, entry["branch"] not in waiting) for entry in seen.values()]


def _push(run, args, repo: Path, entry: dict[str, str], ledger: Path) -> str:
    """Push one crash branch through push-branch.py, from a temporary worktree of it so a gate sees the
    leftover tree. Returns `yes`, `pending` (the remote was unreachable) or `no` (halted)."""
    before = len(split_lines(read_exact(ledger))) if ledger.is_file() else 0
    holder = Path(tempfile.mkdtemp(prefix="aididit-crash-"))
    tree = holder / "tree"
    try:
        if _git(run, repo, "worktree", "add", "-q", str(tree), entry["branch"]).returncode != 0:
            return "no"
        command = [sys.executable, str(PUSH_SCRIPT), "--repo", str(tree), "--remote", args.remote]
        command += [
            "--branch",
            entry["branch"],
            "--ledger",
            str(ledger),
            "--config",
            str(Path(args.config).resolve()),
        ]
        command += ["--base", entry["base"]] if entry["base"] else []
        done = run(command, capture_output=True, text=True, check=False)
        if done.stderr:
            print(done.stderr.strip(), file=sys.stderr)
        written = split_lines(read_exact(ledger))[before:]
    finally:
        with contextlib.suppress(Stop):
            _git(run, repo, "worktree", "remove", "--force", str(tree))
        shutil.rmtree(holder, ignore_errors=True)
        with contextlib.suppress(Stop):
            _git(run, repo, "worktree", "prune")
    if done.returncode == 0 and any(" PUSHED " in line for line in written):
        return "yes"
    return "pending" if done.returncode == 0 else "no"


def _stop(ledger: Path, now: datetime, link: str, stop: Stop) -> int:
    _append(ledger, now, "SETASIDESTOP", {"link": link, "reason": stop.reason})
    print(f"STOP {stop.reason}")
    for line in stop.details:
        print(line)
    print(f"set-aside: stop and ask ({stop.reason}); nothing was lost", file=sys.stderr)
    return 3


def _set_aside(args, run, now: datetime) -> int:
    repo, ledger = args.repo, args.ledger
    changes = _leftovers(read_changes(run, repo), args.board)
    if not changes:
        print("CLEAN")
        return 0
    state, link = _crash_state(ledger)
    try:
        reasons = {"none": "no-crash", "twice": "cut-off-twice", "running": "link-running"}
        if state != "crash":
            raise Stop(reasons[state], _describe(changes))
        lane_branch = _check_git_state(run, repo, _expected_branch(args, args.handoff))
        unmerged = [c.path for c in changes if "U" in c.status or c.status in ("AA", "DD")]
        if unmerged:
            raise Stop("unmerged-paths", [f"  {neutralise(path)}" for path in unmerged])
        areas = _areas(args.handoff, args.kickoff)
        outside = classify(run, repo, changes, areas)
        if outside:
            reason = "no-areas" if not areas else "outside-areas"
            raise Stop(reason, [f"  {neutralise(path)} ({why})" for path, why in outside])
        crash = f"crash/{args.lane}/{now.astimezone(UTC).strftime('%Y%m%dT%H%M%SZ')}"
        if _branch_exists(run, repo, args.remote, crash):
            raise Stop("branch-exists", [f"  {neutralise(crash)}"])
        base = _git(run, repo, "rev-parse", "HEAD").stdout.strip()
        files = _paths(changes)
        sha = _move(run, repo, args.lane, link, lane_branch, crash, files, _staged_away(changes))
    except Stop as stop:
        return _stop(ledger, now, link, stop)
    fields = {"link": link, "lane": args.lane, "branch": crash, "sha": sha, "base": base, "files": len(files)}
    _append(ledger, now, "SETASIDE", {**fields, "from": lane_branch})
    try:
        if _git(run, repo, "switch", lane_branch).returncode != 0:
            raise Stop("switch-failed", [f"  the leftovers are committed on {neutralise(crash)} ({sha})"])
    except Stop as stop:
        return _stop(ledger, now, link, stop)
    entry = {"branch": crash, "sha": sha, "base": base}
    pushed = _push(run, args, repo, entry, ledger)
    print(f"SETASIDE branch={neutralise(crash)} sha={sha} base={base} files={len(files)} pushed={pushed}")
    return 4 if pushed == "no" else 0


def _push_pending(args, run) -> int:
    for entry in _pending(args.ledger):
        if (
            _git(run, args.repo, "show-ref", "--verify", "-q", f"refs/heads/{entry['branch']}").returncode
            != 0
        ):
            print(f"MISSING {neutralise(entry['branch'])}")
            return 3
        outcome = _push(run, args, args.repo, entry, args.ledger)
        print({"yes": "PUSHED", "pending": "PENDING", "no": "BLOCKED"}[outcome], neutralise(entry["branch"]))
        if outcome == "no":
            return 4
    return 0


def _report(args) -> int:
    for entry, pushed in _all_set_aside(args.ledger):
        tail = " pushed=yes" if pushed else " pushed=no local only, not yet saved off the box"
        print(f"CRASHBRANCH {neutralise(entry['branch'])} sha={neutralise(entry['sha'])}{tail}")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Set a crashed link's unsaved changes aside and push them.")
    parser.add_argument("--lane", required=True)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--handoff", type=Path)
    parser.add_argument("--kickoff", type=Path)
    parser.add_argument("--branch")
    parser.add_argument("--board", default=DEFAULT_BOARD)
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--config", type=Path, default=Path(CONFIG_FILE))
    parser.add_argument("--push-pending", action="store_true")
    parser.add_argument("--report", action="store_true")
    return parser


def main(
    argv: Sequence[str] | None = None,
    run: Callable = subprocess.run,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    args = _parser().parse_args(argv)
    args.handoff = args.handoff or args.ledger.parent / "handoff.md"
    args.kickoff = args.kickoff or args.ledger.parent / "ideate.prompt.md"
    if not LANE_ID.match(args.lane):
        print(f"set-aside: not a lane id: {args.lane!r}", file=sys.stderr)
        return 2
    if args.report:
        return _report(args)
    try:
        if _git(run, args.repo, "rev-parse", "--git-dir").returncode != 0:
            print(f"set-aside: not a git repository: {args.repo}", file=sys.stderr)
            return 2
        return _push_pending(args, run) if args.push_pending else _set_aside(args, run, now())
    except Stop as stop:
        print(f"STOP {stop.reason}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
