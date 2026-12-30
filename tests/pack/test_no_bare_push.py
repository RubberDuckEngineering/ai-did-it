"""Feature: no stage pushes with a bare `git push`; every push goes through `scripts/push-branch.py`.

`push-branch.py` is the one place that runs the project's push gates, refuses a push when no gate is set
and the project has not opted out, never forces, times every git call out and records a transient failure.
A prompt that tells the agent to run `git push` itself skips all of that, and a force flag or a `+` refspec
skips the one rule that keeps a lane from rewriting a shared branch. The prompts are read by a model, so
the only check there is on them is a search of their text.

Acceptance criteria
- Given every Markdown prompt under the pack (the stages, `shared/`, the personas, the templates), when its
  text is searched, then no `git push` is found in any shape (plain, in a fence, in a table cell, in inline
  code, with options between `git` and `push`, split by a line continuation or a line break) outside the
  short list of reviewed exceptions below.
- Given a line that mentions a push and carries `--force`, `--force-with-lease`, `-f` or a `+refspec`, when
  the text is searched, then it is found.
- Given an exception on the list that no longer exists in the prompts, when the test runs, then it fails,
  so the list cannot grow stale.
- Given the Deliver stage, when it pushes its retro commit, then it runs the same `push-branch.py` command
  as Iterate and stops the same way on a gate failure, a refusal or a failed push.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from aididit._pack import PACK_DIR

ROOT = Path(__file__).resolve().parents[2]
ITERATE = "stages/iterate/speckit.aididit.iterate.md"
DELIVER = "stages/deliver/speckit.aididit.deliver.md"
# `git`, any options (`-C dir`, `-c k=v`, `--no-pager`), then `push`; quotes, backticks and emphasis marks may
# sit between the words, and so may a line break.
_BETWEEN = r"[\s`'\"*]+"
_OPTION = r"-{1,2}[A-Za-z][\w-]*(?:=\S+)?(?:\s+[^\s`'\"*-]\S*)?"
GIT_PUSH = re.compile(rf"\bgit(?:{_BETWEEN}{_OPTION})*{_BETWEEN}push\b")
PUSH_WORD = re.compile(r"\bpush\b")
FORCE = re.compile(r"(?<![\w-])(?:--force(?:-with-lease)?|-f|\+[A-Za-z][\w./:-]*)(?![\w-])")
CONTINUATION = re.compile(r"\\[ \t]*\r?\n[ \t]*")
# (file under src/aididit/pack, a fragment of the line, why it is allowed). Everything else must not push.
ALLOWED = (
    (
        ITERATE,
        "git push [-u] origin <branch>",
        "says which single command push-branch.py runs, so the reader knows it names one branch and no more",
    ),
)


def search(text: str) -> list[str]:
    """The lines of `text` that run `git push` themselves, or mention a push with a force flag or refspec."""
    joined = CONTINUATION.sub(" ", text)
    lines = joined.split("\n")
    bare = {joined.count("\n", 0, match.start()) for match in GIT_PUSH.finditer(joined)}
    forced = {n for n, line in enumerate(lines) if PUSH_WORD.search(line) and FORCE.search(line)}
    return [lines[n].strip() for n in sorted(bare | forced)]


def _hits(files: list[Path], root: Path) -> list[tuple[str, str]]:
    found = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        found.extend((relative, line) for line in search(path.read_text(encoding="utf-8")))
    return found


def _prompts() -> list[Path]:
    return sorted(PACK_DIR.rglob("*.md"))


def _pack_hits() -> list[tuple[str, str]]:
    return _hits(_prompts(), PACK_DIR)


def _allowed(relative: str, line: str) -> bool:
    return any(file == relative and fragment in line for file, fragment, _ in ALLOWED)


def _text(rel: str) -> str:
    return (PACK_DIR / rel).read_text(encoding="utf-8")


SHAPES = {
    "plain": "git push",
    "in a fence": "```bash\ngit commit -m x\ngit push\n```",
    "in a table cell": "| Step | Command |\n|---|---|\n| save | `git push` |",
    "in inline code": "Then run `git push origin HEAD` and go on.",
    "with a remote and a branch": "git push origin HEAD",
    "with an upstream flag": "git push -u origin my-branch",
    "two spaces": "git  push",
    "a tab": "git\tpush",
    "options between": "git -C worktree push",
    "a config option": "git -c push.default=current push",
    "a long option": "git --no-pager push origin",
    "a line continuation": "git \\\n  push origin HEAD",
    "a line break in prose": "then run git\npush to save it",
    "backticks apart": "run `git` `push` now",
    "in a numbered step": "3. Push with `git push` and carry on",
}
FORCED = {
    "force": "git push --force",
    "force with lease": "git push --force-with-lease origin x",
    "short force": "git push -f",
    "a plus refspec": "git push origin +my-branch",
    "a plus refspec with a ref": "git push origin +refs/heads/x:refs/heads/x",
    "force on the script": "python .specify/extensions/aididit/scripts/push-branch.py --ledger l.md --force",
    "force before push": "run it with --force to push the branch",
}
CLEAN = {
    "the script": "python .specify/extensions/aididit/scripts/push-branch.py --ledger .specify/l.md --strict",
    "the script on two lines": "python scripts/push-branch.py \\\n  --ledger l.md --strict",
    "prose about pushing": "A late push can land new findings; push back on the panel.",
    "never force prose": "Never force-push before Deliver.",
    "a past tense": "git pushed nothing; the commits pushed earlier stay",
    "a different git command": "git fetch origin && git merge origin/main",
    "a plus in prose": "tests +3 added; push the button",
    "a flag on another command": "gh label create bug --force",
    "a short flag on another line": "Use -f for the file. Then commit.",
    "empty": "",
}


@pytest.mark.parametrize("text", SHAPES.values(), ids=SHAPES.keys())
def test_the_search_finds_a_bare_push_in_every_shape(text):
    assert search(text), text


@pytest.mark.parametrize("text", FORCED.values(), ids=FORCED.keys())
def test_the_search_finds_a_force_flag_or_a_plus_refspec_on_a_push(text):
    assert search(text), text


@pytest.mark.parametrize("text", CLEAN.values(), ids=CLEAN.keys())
def test_the_search_leaves_the_push_script_and_plain_prose_alone(text):
    assert search(text) == [], text


def test_the_search_names_the_line_it_found_not_the_text_around_it():
    text = "first line\nsecond line\n```bash\ngit push\n```\nlast line"

    assert search(text) == ["git push"]


def test_a_prompt_file_with_a_bare_push_is_found_and_one_with_the_script_is_not(tmp_path):
    bad, good = tmp_path / "bad.md", tmp_path / "good.md"
    bad.write_text("# Stage\n\n```bash\ngit commit -m x\ngit push\n```\n", encoding="utf-8")
    good.write_text(
        "# Stage\n\n```bash\npython scripts/push-branch.py --ledger l.md --strict\n```\n", "utf-8"
    )

    assert _hits([bad, good], tmp_path) == [("bad.md", "git push")]


def test_the_search_covers_every_stage_and_the_shared_prompts():
    names = {path.relative_to(PACK_DIR).as_posix() for path in _prompts()}

    assert {ITERATE, DELIVER, "shared/lane-contract.md", "shared/pipeline-guide.md"} <= names
    assert any(name.startswith("personas/") for name in names)
    assert len(names) >= 20


def test_no_prompt_pushes_except_through_push_branch_outside_the_reviewed_exceptions():
    hits = [(file, line) for file, line in _pack_hits() if not _allowed(file, line)]

    assert hits == []


def _stale(allowed, hits: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The exceptions in `allowed` that no line in `hits` matches any more."""
    return [
        (file, fragment)
        for file, fragment, _ in allowed
        if not any(f == file and fragment in line for f, line in hits)
    ]


def test_every_reviewed_exception_is_still_in_the_prompts():
    assert _stale(ALLOWED, _pack_hits()) == []
    assert all(reason for _, _, reason in ALLOWED)


def test_an_exception_whose_line_is_gone_is_reported_stale_and_one_that_is_there_is_not():
    hits = [("a.md", "see git push [-u] x"), ("b.md", "other")]

    assert _stale((("a.md", "git push [-u]", "why"), ("a.md", "git push -f", "why")), hits) == [
        ("a.md", "git push -f")
    ]
    assert _stale((("b.md", "git push [-u]", "why"),), hits) == [("b.md", "git push [-u]")]
    assert _stale((("a.md", "git push [-u]", "why"),), hits) == []


def _command(text: str) -> str:
    found = re.search(r"python \.specify/extensions/aididit/scripts/push-branch\.py --ledger \S+", text)
    assert found, "no push-branch.py command"
    return found.group(0)


def test_deliver_pushes_its_retro_with_the_command_iterate_uses():
    assert _command(_text(DELIVER)) == _command(_text(ITERATE))


def test_deliver_pushes_in_strict_mode_because_the_retro_cannot_ride_the_pr_unpushed():
    text = _text(DELIVER)
    phase = text[text.index("## Phase 4") : text.index("## Phase 5")]

    assert "push-branch.py --ledger .specify/aididit/lanes/<lane-id>/ledger.md --strict" in phase
    assert "git commit" in phase and phase.index("git commit") < phase.index("push-branch.py")


@pytest.mark.parametrize(
    "words",
    [
        ("`3`", "**Stop and ask the human.**", "Never force, never merge automatically"),
        ("`4`", "**Hard halt.**", "push.allow_ungated: true", "`PUSHBLOCKED`"),
        ("`5`", "**Stop**", "`PUSHFAIL`"),
    ],
    ids=["rejected", "gate-or-no-gate", "transient"],
)
def test_deliver_stops_on_every_exit_code_the_way_iterate_does(words):
    text = _text(DELIVER)
    phase = text[text.index("## Phase 4") : text.index("## Phase 5")]
    row = next((line for line in phase.split("\n") if line.startswith(f"| {words[0]} |")), "")

    assert row, f"Phase 4 has no row for exit {words[0]}"
    assert all(word in row for word in words[1:])


def test_deliver_runs_the_secret_scan_and_names_the_gates_before_it_pushes():
    text = _text(DELIVER)
    phase = text[text.index("## Phase 4") : text.index("## Phase 5")]

    assert "Secret scan before persisting" in phase
    assert "push.gates" in phase
    assert "a finding is a hard halt" in phase


def test_deliver_pushes_the_check_attaching_commit_the_same_way():
    text = _text(DELIVER)
    section = text[text.index("### 5b") : text.index("### 5c")]

    assert "push-branch.py" in section or "Phase 4 command" in section
