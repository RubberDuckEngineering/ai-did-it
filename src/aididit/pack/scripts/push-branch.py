#!/usr/bin/env python3
"""Push the current branch after a task's commit, so a lost machine loses at most one task.

Iterate calls this after every task commit (Phase 1) and at its start. Uses only Python's standard
library, runs every command as an argument list (never a shell), and never forces anything.

    python .specify/extensions/aididit/scripts/push-branch.py --ledger <lane ledger.md> [--strict]
        [--repo DIR] [--remote origin] [--branch NAME] [--config FILE] [--gate JSON]... [--gate-timeout S]
        [--push-timeout S] [--base COMMIT]

What it does, in order:
  1. Refuses to push the remote's default branch (from `git symbolic-ref refs/remotes/<remote>/HEAD`,
     else main or master), a detached HEAD, or a branch name that could be read as a forced refspec.
  2. Reads the project's push settings from the config file (`push:` section: `gates`, one line of JSON
     holding a list of argument lists; `allow_ungated`; `gate_timeout_seconds`). With no gate and no
     `allow_ungated: true` the push is halted (fail closed). A malformed setting also halts it, and so
     does a config holding any line break but LF or CRLF (U+2028, a lone CR and the rest): a setting hidden
     behind one would look like part of a comment to a person and be live for the script.
  3. Runs every gate (the config's, then any `--gate`) with a timeout. A gate that fails, times out or
     cannot start halts the push. Gate output is thrown away: only the gate's name and exit code are
     recorded, so a scanner can never echo a secret into the ledger. It goes to a file, not a pipe, so a
     child the gate left running cannot hold a pipe open past the timeout (`reason=gate-timeout`, exit 4,
     at the timeout on every OS). Each gate is told what is about to
     leave the machine: the environment variable AIDIDIT_PUSH_RANGE and any `{range}` in its arguments
     hold `<upstream>..<branch>`, or `<remote default>..<branch>` on the first push, or just `<branch>`
     when no remote-tracking ref is known (everything reachable). `--base <commit>` starts the range
     there instead, whatever the upstream is: `<commit>..<branch>`. A base that is not one commit halts.
  4. Runs `git push --porcelain [-u] <remote> <branch>`, naming one branch: never `--all`, `--mirror`,
     `--tags`, a force flag or a `+` refspec. `-u` is added only when the branch has no upstream yet.
     The push has its own timeout (`--push-timeout`, 300 s) and a push that times out is recorded as
     transient. Every other git call has 30 s, and one that does not answer halts the push (exit 4).
     Git runs with LC_ALL=C so its messages match the patterns below, with terminal prompts off, and
     with `ssh -o BatchMode=yes ...` unless GIT_SSH_COMMAND, GIT_SSH or `core.sshCommand` is already
     set, so an SSH remote can never wait for a passphrase.

Every outcome appends one line to the ledger: PUSHED, PUSHFAIL, PUSHREJECTED, PUSHBLOCKED or
PUSHREFUSED (`shared/lane-contract.md` section 3 lists them; the resume scan ignores them).

Exit codes (EXIT_MEANINGS): 0 pushed, or the remote was unreachable or failed transiently and
PUSHFAIL was recorded so the lane can continue; 3 stop and ask: the remote rejected the push (it
diverged), the failure is not a recognised transient one, or the branch is refused; 4 hard halt: a
gate failed, timed out or is missing, or the setting is malformed; 5 with --strict, the push failed
transiently (Phase 3 cannot open the PR without it). A run outside a git repository exits 2.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

DEFAULT_TIMEOUT = 120.0
PUSH_TIMEOUT = 300.0
GIT_TIMEOUT = 30.0
SSH_COMMAND = "ssh -o BatchMode=yes -o ConnectTimeout=30 -o ServerAliveInterval=15 -o ServerAliveCountMax=3"
RANGE_PLACEHOLDER = "{range}"
FALLBACK_DEFAULTS = ("main", "master")
UNSAFE_FIELD = re.compile(r"[^A-Za-z0-9._/+:@-]")
FIELD_LIMIT = 100
LABEL_LIMIT = 40
TEXT_LIMIT = 500
CUT_MARK = "...[cut]"
# The ONE escape for text a worker, a remote or the file system chose and a pack script prints
# (`neutralise`, below). It lives here, beside `safe_field`, and every other script loads it from this file
# (`peek-lane.py`, `validate-handoff.py`, `set-aside.py`, `resume-scan.py`, `rebuild-lanes.py`): change the
# rule here and nowhere else. `tests/pack/test_shared_escape.py` holds the one table of characters that
# every one of those scripts must escape the same way, and `tests/pack/test_shared_escape_guard.py` fails
# when a script keeps a copy of its own or is not classified.
# Escaped by Unicode category: control, format, unassigned, private use, surrogate, line and paragraph
# separator. Every space but the plain one (category Zs) is escaped too. The tables are those of the Python
# that runs this script: a character assigned in a newer Unicode than that is unassigned (Cn) here, and
# escaped, which is the safe way to be wrong.
ESCAPED_CATEGORIES = frozenset({"Cc", "Cf", "Cn", "Co", "Cs", "Zl", "Zp"})
# Escaped whatever their category: the replacement character, the angle-bracket look-alikes, and the
# characters Unicode files under letters and marks that draw nothing (variation selectors, the grapheme
# joiner, Hangul and Braille blanks, Khmer inherent vowels, Mongolian free variation selectors).
ESCAPED_CODES = frozenset(
    {
        0xFFFD,
        0x2039,
        0x203A,
        0x2329,
        0x232A,
        0x27E8,
        0x27E9,
        0x3008,
        0x3009,
        0xFE64,
        0xFE65,
        0xFF1C,
        0xFF1E,
        0x034F,
        0x115F,
        0x1160,
        0x17B4,
        0x17B5,
        0x2800,
        0x3164,
        0xFFA0,
        *range(0x180B, 0x1810),
        *range(0xFE00, 0xFE10),
        *range(0xE0100, 0xE01F0),
    }
)
CONFIG_FILE = ".specify/extensions/aididit/aididit-config.yml"
EXIT_MEANINGS = {
    0: "pushed, or an unreachable or transient failure was recorded and the lane continues",
    3: "stop and ask: rejected or diverged, an unrecognised failure, or a refused branch",
    4: "hard halt: a gate failed, timed out or is missing, a setting is malformed, or git did not answer",
    5: "with --strict, the push failed transiently and the PR cannot open without it",
}
TRANSIENT = re.compile(
    r"timed out|timeout|rpc failed|returned error: 5\d\d|early eof|hung up unexpectedly|temporary failure",
    re.IGNORECASE,
)
UNREACHABLE = re.compile(
    r"does not appear to be a git repository|could not resolve host|connection refused|"
    r"network is unreachable|could not read from remote repository",
    re.IGNORECASE,
)
REJECTED = re.compile(r"\[(?:remote )?rejected\]", re.IGNORECASE)


class PushConfig(NamedTuple):
    gates: list
    allow_ungated: bool
    timeout: float


def safe_field(value: str, limit: int = FIELD_LIMIT) -> str:
    """A value fit for a ledger field: only `A-Z a-z 0-9 . _ / + : @ -`, every other character (a space,
    a newline, `=`, a control character, anything non-ASCII) becomes `_`, at most `limit` long. A ledger
    entry is one line of `key=value` fields, and an entry the resume scan reads decides whether a link
    finished, so no value that came from outside may add a field or a line. `set-aside.py` uses this
    same function."""
    return UNSAFE_FIELD.sub("_", value)[:limit]


# `str.splitlines` ends a line at more than a line feed: U+2028, U+2029, U+0085, a lone carriage return, a
# vertical tab, a form feed and U+001C to U+001E, and `read_text` turns a lone carriage return into a line
# feed first. A viewer draws some of these as a line end and some as nothing, so text hidden behind one looks
# like part of one line to a person and is a line of its own to Python. Every script that reads a config, a
# ledger or a task list splits it here: on the line feed only, a CRLF losing its CR; the config also rejects
# the rest (below).
OTHER_LINE_BREAKS = "".join(chr(code) for code in (0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029))
LONE_CR = re.compile(r"\r(?!\n)")
LINE_BREAK_MESSAGE = "the config holds a line break other than LF or CRLF"


def has_other_line_break(text: str) -> bool:
    """Whether the text holds a line break that is neither LF nor the CR of a CRLF."""
    return LONE_CR.search(text) is not None or any(character in text for character in OTHER_LINE_BREAKS)


def split_lines(text: str) -> list[str]:
    """The lines of the text, split on the line feed only; one CR before it is dropped. No empty last line."""
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    return lines[:-1] if lines[-1] == "" else lines


def read_exact(path: Path) -> str:
    """The file's text as written: no line ending is translated (a lone CR stays one). Not valid UTF-8 raises
    UnicodeDecodeError, as reading text does."""
    return path.read_bytes().decode("utf-8")


def _escaped(character: str) -> bool:
    """Whether the character is shown as an escape: not a tab, not the plain space, and not visible text."""
    if character in "\t ":
        return False
    category = unicodedata.category(character)
    return (
        character in "<>"
        or ord(character) in ESCAPED_CODES
        or category in ESCAPED_CATEGORIES
        or category == "Zs"
    )


def _escape(character: str) -> str:
    code = ord(character)
    if character == "\\":
        return "\\\\"
    if character == "\r":
        return "\\r"
    if not _escaped(character):
        return character
    if code < 0x100:
        return f"\\x{code:02x}"
    return f"\\u{code:04x}" if code < 0x10000 else f"\\U{code:08x}"


def neutralise(text: str) -> str:
    """The text made safe to SHOW (never to pass to git): cut, then every character that could form a tag or
    hide text escaped. A branch, a lane folder or an item named by someone else is shown through this."""
    escaped = "".join(_escape(character) for character in text[:TEXT_LIMIT])
    return escaped + CUT_MARK if len(text) > TEXT_LIMIT else escaped


class Halt(Exception):
    """A decision to stop, with the ledger line and exit code that go with it."""

    def __init__(self, code: int, kind: str, rest: str, message: str, branch: str | None = None):
        super().__init__(message)
        self.code, self.kind, self.rest, self.branch = code, kind, rest, branch


def _value(raw: str) -> str:
    return raw.split("#", 1)[0].strip()


def push_config(text: str) -> PushConfig:
    """The `push:` settings of a config file; raises ValueError when a setting is malformed, and when the text
    holds any line break but LF or CRLF, wherever it sits (the message names nothing of the text)."""
    if has_other_line_break(text):
        raise ValueError(LINE_BREAK_MESSAGE)
    gates: list[list[str]] = []
    allow_ungated, timeout, in_push = False, DEFAULT_TIMEOUT, False
    for raw in split_lines(text):
        if raw[:1] not in ("", " ", "\t", "#"):
            in_push = raw.strip() == "push:"
            continue
        key, _, value = raw.strip().partition(":")
        if not in_push:
            continue
        if key == "gates":
            text_after = value.strip()
            parsed, end = json.JSONDecoder().raw_decode(text_after)
            leftover = text_after[end:].strip()
            if leftover and not leftover.startswith("#"):
                raise ValueError("gates: unexpected text after the list")
            gates = _gates(parsed)
        elif key == "allow_ungated":
            flag = _value(value).lower()
            if flag not in ("true", "false"):
                raise ValueError("allow_ungated must be true or false")
            allow_ungated = flag == "true"
        elif key == "gate_timeout_seconds":
            timeout = float(_value(value))
    return PushConfig(gates, allow_ungated, timeout)


def _argv_ok(argv) -> bool:
    return isinstance(argv, list) and bool(argv) and all(isinstance(part, str) and part for part in argv)


def _gate_ok(gate) -> bool:
    """An argument list, or `{"name": <non-empty text>, "argv": <an argument list>}` and nothing else."""
    if isinstance(gate, dict):
        name = gate.get("name")
        named = isinstance(name, str) and bool(name.strip())
        return set(gate) == {"name", "argv"} and named and _argv_ok(gate["argv"])
    return _argv_ok(gate)


def _gates(parsed) -> list:
    if not (isinstance(parsed, list) and all(_gate_ok(gate) for gate in parsed)):
        raise ValueError("each gate must be an argument list, or an object with a name and an argv")
    return parsed


def _argv(gate) -> list[str]:
    return gate["argv"] if isinstance(gate, dict) else gate


def classify(returncode: int, output: str) -> str:
    """pushed, unreachable or transient (record and carry on), or stop (stop and ask)."""
    if returncode == 0:
        return "pushed"
    if REJECTED.search(output):
        return "stop"
    if TRANSIENT.search(output):
        return "transient"
    if UNREACHABLE.search(output):
        return "unreachable"
    return "stop"


def _record(ledger: Path, kind: str, branch: str, rest: str) -> None:
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%MZ")
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(f"- {stamp} {kind} link=iterate branch={safe_field(branch) or 'HEAD'}{rest}\n")


def _git_env() -> dict[str, str]:
    """Git's environment: no terminal prompt, and English messages so the patterns below match."""
    return {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}


def _quick(run, repo: Path, *args: str):
    """A short git call. One that does not answer in GIT_TIMEOUT halts the push."""
    try:
        return run(
            ["git", *args],
            cwd=repo,
            capture_output=True,
            text=True,
            env=_git_env(),
            timeout=GIT_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        raise Halt(
            4,
            "PUSHBLOCKED",
            " reason=git-timeout",
            f"git {args[0]} did not answer in {GIT_TIMEOUT:g} s: not pushed",
        ) from None


def _default_branches(run, repo: Path, remote: str) -> tuple[str, ...]:
    head = _quick(run, repo, "symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD")
    if head.returncode == 0 and head.stdout.strip().startswith(f"{remote}/"):
        return (head.stdout.strip()[len(remote) + 1 :],)
    return FALLBACK_DEFAULTS


def _refuse_bad_name(branch: str) -> None:
    """A name no ref can have (empty, a control character) or that could be read as a forced refspec."""
    if not branch or any(ord(char) < 32 or ord(char) == 127 for char in branch):
        shown = f"'{neutralise(branch)}'"
        raise Halt(3, "PUSHREFUSED", " reason=bad-branch-name", f"{shown} is not a branch name", branch)
    if branch.startswith(("+", "-")) or ":" in branch:
        shown = f"'{neutralise(branch)}'"
        raise Halt(3, "PUSHREFUSED", " reason=bad-branch-name", f"{shown} is not a safe branch name", branch)


def _check_branch(run, repo: Path, remote: str, branch: str | None) -> str:
    if branch is None:
        current = _quick(run, repo, "symbolic-ref", "--short", "-q", "HEAD")
        if current.returncode != 0:
            raise Halt(
                3, "PUSHREFUSED", " reason=detached-head", "HEAD is detached: not pushed, stop and ask"
            )
        branch = current.stdout.strip()
    _refuse_bad_name(branch)
    if branch in _default_branches(run, repo, remote):
        shown = neutralise(branch)
        raise Halt(
            3, "PUSHREFUSED", " reason=default-branch", f"{shown} is the default branch: not pushed", branch
        )
    return branch


def _label(gate) -> str:
    """What the ledger calls a gate: the name the project gave it, else the program's stem. Either way it
    is a safe field, at most LABEL_LIMIT long."""
    name = gate["name"] if isinstance(gate, dict) else Path(gate[0]).stem or "gate"
    return safe_field(name, LABEL_LIMIT)


def _run_gates(run, repo: Path, gates: list, timeout: float, push_range: str) -> None:
    """Run every gate. A gate's output goes to a file that is thrown away, not to a pipe: after the kill at
    the timeout, `communicate()` on a pipe waits for an end of file, and a child the gate started (a stalled
    scanner, an ssh helper) can hold that pipe open, so on Windows the timeout would never return. With no
    pipe there is nothing to wait for, and the halt (`gate-timeout`, exit 4) comes at the timeout, as for
    `_push`."""
    env = {**os.environ, "AIDIDIT_PUSH_RANGE": push_range}
    for gate in gates:
        name = _label(gate)
        argv = [part.replace(RANGE_PLACEHOLDER, push_range) for part in _argv(gate)]
        with tempfile.TemporaryFile() as sink:
            try:
                result = run(argv, cwd=repo, stdout=sink, stderr=subprocess.STDOUT, timeout=timeout, env=env)
            except subprocess.TimeoutExpired:
                raise Halt(
                    4, "PUSHBLOCKED", f" reason=gate-timeout gate={name}", f"gate {name} timed out"
                ) from None
            except OSError:
                raise Halt(
                    4, "PUSHBLOCKED", f" reason=gate-failed gate={name} exit=127", f"gate {name} cannot start"
                ) from None
        if result.returncode != 0:
            code = result.returncode
            raise Halt(
                4,
                "PUSHBLOCKED",
                f" reason=gate-failed gate={name} exit={code}",
                f"gate {name} failed (exit {code})",
            )


def _gates_to_run(args, config_text: str) -> tuple[list, float, bool]:
    try:
        config = push_config(config_text)
        extra = [_gates([json.loads(gate)])[0] for gate in args.gate]
        timeout = args.gate_timeout if args.gate_timeout is not None else config.timeout
    except ValueError:
        raise Halt(
            4, "PUSHBLOCKED", " reason=bad-config", "the push setting is malformed: not pushed"
        ) from None
    return [*config.gates, *extra], timeout, config.allow_ungated


def _upstream(run, repo: Path, branch: str) -> str:
    """The branch's upstream (`origin/feat/x`), or '' when it has none yet."""
    found = _quick(run, repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", f"{branch}@{{upstream}}")
    return found.stdout.strip() if found.returncode == 0 else ""


def _check_base(run, repo: Path, base: str | None) -> None:
    """A `--base` must name one commit. It is never passed to git as an option."""
    if base is None:
        return
    commit = f"{base}^{{commit}}"
    if (
        not base
        or base.startswith("-")
        or _quick(run, repo, "rev-parse", "--verify", "-q", commit).returncode != 0
    ):
        raise Halt(4, "PUSHBLOCKED", " reason=bad-base", f"{base!r} is not a commit: not pushed")


def _push_range(run, repo: Path, remote: str, branch: str, upstream: str, base: str | None = None) -> str:
    """What this push sends: `<base>..<branch>` when a base is given, else `<upstream>..<branch>`, else
    `<remote default>..<branch>`, else `<branch>`."""
    if base:
        return f"{base}..{branch}"
    base = upstream
    for name in () if upstream else _default_branches(run, repo, remote):
        ref = f"refs/remotes/{remote}/{name}"
        if _quick(run, repo, "rev-parse", "--verify", "-q", ref).returncode == 0:
            base = f"{remote}/{name}"
            break
    return f"{base}..{branch}" if base else branch


def _push_env(run, repo: Path) -> dict[str, str]:
    """Git's environment, plus a batch-mode ssh unless the caller has already chosen how to run ssh."""
    env = _git_env()
    unset = "GIT_SSH_COMMAND" not in env and "GIT_SSH" not in env
    if unset and _quick(run, repo, "config", "--get", "core.sshCommand").returncode != 0:
        env["GIT_SSH_COMMAND"] = SSH_COMMAND
    return env


def _push(run, repo: Path, remote: str, branch: str, has_upstream: bool, timeout: float) -> tuple[str, str]:
    """Push one branch. Output goes to a file, not a pipe, so a stalled ssh child that outlives the
    killed git cannot keep the pipe open and hang us on Windows."""
    argv = ["git", "push", "--porcelain", *([] if has_upstream else ["-u"]), remote, branch]
    env = _push_env(run, repo)
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as sink:
        try:
            result = run(
                argv, cwd=repo, stdout=sink, stderr=subprocess.STDOUT, text=True, env=env, timeout=timeout
            )
        except subprocess.TimeoutExpired:
            return "transient", ""
        sink.seek(0)
        output = sink.read()
    return classify(result.returncode, output), output


def main(argv: Sequence[str] | None = None, run: Callable = subprocess.run) -> int:
    parser = argparse.ArgumentParser(description="Push the current branch after a task's commit.")
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--branch")
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=Path(CONFIG_FILE))
    parser.add_argument("--gate", action="append", default=[], help="a JSON list of strings; may be repeated")
    parser.add_argument("--gate-timeout", type=float)
    parser.add_argument("--base", help="the commit the gates' range starts from, instead of the upstream")
    parser.add_argument("--push-timeout", type=float, default=PUSH_TIMEOUT)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    repo = args.repo
    branch = args.branch or "HEAD"
    try:
        if args.branch is not None:
            _refuse_bad_name(args.branch)
        if _quick(run, repo, "rev-parse", "--git-dir").returncode != 0:
            print(f"push-branch: not a git repository: {repo}", file=sys.stderr)
            return 2
        branch = _check_branch(run, repo, args.remote, args.branch)
        config_text = read_exact(args.config) if args.config.is_file() else ""
        gates, timeout, allow_ungated = _gates_to_run(args, config_text)
        if not gates and not allow_ungated:
            raise Halt(4, "PUSHBLOCKED", " reason=no-gate", "no gate is configured: not pushed")
        _check_base(run, repo, args.base)
        upstream = _upstream(run, repo, branch)
        push_range = _push_range(run, repo, args.remote, branch, upstream, args.base)
        _run_gates(run, repo, gates, timeout, push_range)
        sha = _quick(run, repo, "rev-parse", "--short=7", branch).stdout.strip()
        outcome, output = _push(run, repo, args.remote, branch, bool(upstream), args.push_timeout)
    except Halt as halt:
        _record(args.ledger, halt.kind, halt.branch or branch, halt.rest)
        print(f"push-branch: {halt}", file=sys.stderr)
        return halt.code
    if outcome == "pushed":
        used = "+".join(_label(gate) for gate in gates) or "none"
        _record(args.ledger, "PUSHED", branch, f" sha={sha} gate={used}")
        return 0
    if outcome == "stop":
        reason = "rejected" if REJECTED.search(output) else "unclassified"
        _record(args.ledger, "PUSHREJECTED", branch, f" sha={sha} reason={reason}")
        print(
            f"push-branch: the push was not accepted ({reason}): stop and ask, nothing was forced",
            file=sys.stderr,
        )
        return 3
    _record(args.ledger, "PUSHFAIL", branch, f" sha={sha} reason={outcome}")
    print(f"push-branch: the push failed ({outcome}); recorded, the next push will carry it", file=sys.stderr)
    return 5 if args.strict else 0


if __name__ == "__main__":
    sys.exit(main())
