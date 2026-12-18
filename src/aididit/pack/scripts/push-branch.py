#!/usr/bin/env python3
"""Push the current branch after a task's commit, so a lost machine loses at most one task.

Iterate calls this after every task commit (Phase 1) and at its start. Uses only Python's standard
library, runs every command as an argument list (never a shell), and never forces anything.

    python .specify/extensions/aididit/scripts/push-branch.py --ledger <lane ledger.md> [--strict]
        [--repo DIR] [--remote origin] [--branch NAME] [--config FILE] [--gate JSON]... [--gate-timeout S]

What it does, in order:
  1. Refuses to push the remote's default branch (from `git symbolic-ref refs/remotes/<remote>/HEAD`,
     else main or master), a detached HEAD, or a branch name that could be read as a forced refspec.
  2. Reads the project's push settings from the config file (`push:` section: `gates`, one line of JSON
     holding a list of argument lists; `allow_ungated`; `gate_timeout_seconds`). With no gate and no
     `allow_ungated: true` the push is halted (fail closed). A malformed setting also halts it.
  3. Runs every gate (the config's, then any `--gate`) with a timeout. A gate that fails, times out or
     cannot start halts the push. Gate output is thrown away: only the gate's name and exit code are
     recorded, so a scanner can never echo a secret into the ledger.
  4. Runs `git push --porcelain [-u] <remote> <branch>`, naming one branch: never `--all`, `--mirror`,
     `--tags`, a force flag or a `+` refspec. `-u` is added only when the branch has no upstream yet.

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
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

DEFAULT_TIMEOUT = 120.0
PUSH_TIMEOUT = 300
FALLBACK_DEFAULTS = ("main", "master")
CONFIG_FILE = ".specify/extensions/aididit/aididit-config.yml"
EXIT_MEANINGS = {
    0: "pushed, or an unreachable or transient failure was recorded and the lane continues",
    3: "stop and ask: rejected or diverged, an unrecognised failure, or a refused branch",
    4: "hard halt: a gate failed, timed out or is missing, or the push setting is malformed",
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
    gates: list[list[str]]
    allow_ungated: bool
    timeout: float


class Halt(Exception):
    """A decision to stop, with the ledger line and exit code that go with it."""

    def __init__(self, code: int, kind: str, rest: str, message: str):
        super().__init__(message)
        self.code, self.kind, self.rest = code, kind, rest


def _value(raw: str) -> str:
    return raw.split("#", 1)[0].strip()


def push_config(text: str) -> PushConfig:
    """The `push:` settings of a config file; raises ValueError when a setting is malformed."""
    gates: list[list[str]] = []
    allow_ungated, timeout, in_push = False, DEFAULT_TIMEOUT, False
    for raw in text.splitlines():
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


def _gates(parsed) -> list[list[str]]:
    ok = isinstance(parsed, list) and all(
        isinstance(gate, list) and gate and all(isinstance(part, str) and part for part in gate)
        for gate in parsed
    )
    if not ok:
        raise ValueError("each gate must be a non-empty list of strings")
    return parsed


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
        handle.write(f"- {stamp} {kind} link=iterate branch={branch}{rest}\n")


def _git(run, repo: Path, *args: str):
    return run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )


def _default_branch(run, repo: Path, remote: str) -> set[str]:
    head = _git(run, repo, "symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD")
    if head.returncode == 0 and head.stdout.strip().startswith(f"{remote}/"):
        return {head.stdout.strip()[len(remote) + 1 :]}
    return set(FALLBACK_DEFAULTS)


def _check_branch(run, repo: Path, remote: str, branch: str | None) -> str:
    if branch is None:
        current = _git(run, repo, "symbolic-ref", "--short", "-q", "HEAD")
        if current.returncode != 0:
            raise Halt(
                3, "PUSHREFUSED", " reason=detached-head", "HEAD is detached: not pushed, stop and ask"
            )
        branch = current.stdout.strip()
    if branch.startswith(("+", "-")) or ":" in branch:
        raise Halt(3, "PUSHREFUSED", " reason=bad-branch-name", f"{branch!r} is not a safe branch name")
    if branch in _default_branch(run, repo, remote):
        raise Halt(3, "PUSHREFUSED", " reason=default-branch", f"{branch} is the default branch: not pushed")
    return branch


def _label(gate: list[str]) -> str:
    return Path(gate[0]).stem or "gate"


def _run_gates(run, repo: Path, gates: list[list[str]], timeout: float) -> None:
    for gate in gates:
        name = _label(gate)
        try:
            result = run(gate, cwd=repo, capture_output=True, timeout=timeout)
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


def _gates_to_run(args, config_text: str) -> tuple[list[list[str]], float, bool]:
    try:
        config = push_config(config_text)
        extra = [_gates([json.loads(gate)])[0] for gate in args.gate]
        timeout = args.gate_timeout if args.gate_timeout is not None else config.timeout
    except ValueError:
        raise Halt(
            4, "PUSHBLOCKED", " reason=bad-config", "the push setting is malformed: not pushed"
        ) from None
    return [*config.gates, *extra], timeout, config.allow_ungated


def _push(run, repo: Path, remote: str, branch: str) -> tuple[str, str]:
    upstream = _git(run, repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", f"{branch}@{{upstream}}")
    argv = ["push", "--porcelain", *([] if upstream.returncode == 0 else ["-u"]), remote, branch]
    try:
        result = _git(run, repo, *argv)
    except subprocess.TimeoutExpired:
        return "transient", ""
    output = result.stdout + result.stderr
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
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    repo = args.repo
    if _git(run, repo, "rev-parse", "--git-dir").returncode != 0:
        print(f"push-branch: not a git repository: {repo}", file=sys.stderr)
        return 2
    branch = args.branch or "HEAD"
    try:
        branch = _check_branch(run, repo, args.remote, args.branch)
        config_text = args.config.read_text(encoding="utf-8") if args.config.is_file() else ""
        gates, timeout, allow_ungated = _gates_to_run(args, config_text)
        if not gates and not allow_ungated:
            raise Halt(4, "PUSHBLOCKED", " reason=no-gate", "no gate is configured: not pushed")
        _run_gates(run, repo, gates, timeout)
    except Halt as halt:
        _record(args.ledger, halt.kind, branch, halt.rest)
        print(f"push-branch: {halt}", file=sys.stderr)
        return halt.code
    sha = _git(run, repo, "rev-parse", "--short=7", branch).stdout.strip()
    outcome, output = _push(run, repo, args.remote, branch)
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
