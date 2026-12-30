"""Feature: the resume rules that only a prompt states are pinned, so a rewording or a deletion is seen.

`resume-scan.py` and `resume-point.py` do the arithmetic and have tests of their own. Four rules around them
live in prompt text, and a model reads that text, so the only check on them is a search for a distinctive
fragment: the rule to act on every scan line without asking, the rule to take the first unfinished task and
not redo a finished one, the rule that the caller passes the project's lane limit, and the rule for the one
file the orchestrator keeps for a person to continue from. A failure names the file and says the rule is
pinned: change the test together with the rule.

Acceptance criteria
- Given Assemble's resume check, when the scan prints a line, then the prompt says to act on every line
  without asking, and a change to that sentence fails a test.
- Given a fresh clone, when Iterate looks for where to resume, then it takes the first unfinished task and
  does not redo a finished one, and a change to that sentence fails a test.
- Given `resume-scan.py` is run without `--max-parallel`, when the batch is sized, then it is not capped, so
  the Assemble prompt, the config template and the script's own docstring each say the caller must pass it.
- Given `ORCHESTRATOR-RESUME.md`, when a prompt writes it, then a prompt reads it (Phase 0e of Assemble and
  Draft's widening check), no prompt names it that this test does not know, and an existing file is never
  deleted.
- Given the two places that told the agent to push without naming a command, when they are read, then each
  names `scripts/push-branch.py`.
"""

from __future__ import annotations

import re

import pytest

from aididit._pack import PACK_DIR

ASSEMBLE = "stages/assemble/speckit.aididit.assemble.md"
ITERATE = "stages/iterate/speckit.aididit.iterate.md"
CONTRACT = "shared/lane-contract.md"
RETRO = "shared/retro.md"
CONFIG = "aididit-config.template.yml"
SCAN = "scripts/resume-scan.py"
FILE = "ORCHESTRATOR-RESUME.md"
PATH = f"`.specify/aididit/lanes/{FILE}`"
PINNED = "the resume rule is pinned: change the test with the rule"


def _text(rel: str) -> str:
    return (PACK_DIR / rel).read_text(encoding="utf-8")


def _flat(rel: str) -> str:
    """The file's text with comment marks and line wraps squashed, so a sentence wrapped over lines is one."""
    return " ".join(re.sub(r"\n\s*(?:#\s?)?", " ", _text(rel)).split())


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    following = text.find("\n## ", start + len(heading))
    return text[start : following if following != -1 else len(text)]


def _pinned(rel: str, text: str, fragment: str) -> None:
    assert fragment in text, f"{rel}: {PINNED} ({fragment!r})"


# The rule to restart without asking, and the lone resume sentence in Iterate.
def test_assemble_acts_on_every_scan_line_without_asking():
    phase0 = _section(_text(ASSEMBLE), "## Phase 0: Preflight")

    _pinned(
        ASSEMBLE,
        phase0,
        "Exit 1 means at least one `RESUME`, `NEXT` or `ASK` line. Act on every line without asking:",
    )


def test_iterate_takes_the_first_unfinished_task_and_does_not_redo_a_finished_one():
    step0 = _section(_text(ITERATE), "## Step 0")

    _pinned(ITERATE, step0, "Take that task next; do not redo the finished ones.")


# Without --max-parallel the batch is not capped: the caller passes it, and three places say so.
CALLER_PASSES_THE_LIMIT = (
    "The caller must pass `--max-parallel` from `lanes.max_parallel`; "
    "without it the batch is not capped by the project's limit."
)


@pytest.mark.parametrize("rel", [ASSEMBLE, CONFIG, SCAN], ids=["assemble", "template", "script"])
def test_the_caller_must_pass_the_lane_limit_and_the_prompt_the_template_and_the_script_say_so(rel):
    _pinned(rel, _flat(rel), CALLER_PASSES_THE_LIMIT)


def test_assemble_passes_the_lane_limit_when_it_runs_the_scan():
    phase0 = _section(_text(ASSEMBLE), "## Phase 0: Preflight")

    assert (
        "resume-scan.py --batch-size <lanes.resume_batch_size> --max-parallel <lanes.max_parallel>" in phase0
    )


# ORCHESTRATOR-RESUME.md: written by Assemble and every report; read by Phase 0e and Draft's widening check.
WRITES = (
    (ASSEMBLE, "rewrite the whole file (not a diff)"),
    (CONTRACT, f"update {PATH}"),
)
READS = (
    (ASSEMBLE, f"read {PATH}"),
    (CONTRACT, f"every sibling lane's allowed paths in {PATH}"),
)


def _present(pairs) -> list[str]:
    return [rel for rel, fragment in pairs if fragment in _text(rel)]


def test_a_prompt_that_writes_the_resume_file_has_a_prompt_that_reads_it_and_the_reverse():
    writers, readers = _present(WRITES), _present(READS)

    assert bool(writers) == bool(readers), f"written by {writers}, read by {readers}"
    assert len(writers) == len(WRITES) and len(readers) == len(READS), (
        f"written by {writers}, read by {readers}"
    )


def test_every_prompt_that_names_the_resume_file_is_one_this_test_knows():
    known = {rel for rel, _ in (*WRITES, *READS)}
    named = {
        path.relative_to(PACK_DIR).as_posix()
        for path in PACK_DIR.rglob("*.md")
        if FILE in path.read_text("utf-8")
    }

    assert named == known, (
        f"unclassified: {sorted(named - known)}, no longer naming it: {sorted(known - named)}"
    )


def test_phase_0e_reads_the_resume_file_as_data_after_the_scan_and_the_ledgers_decide():
    phase0 = _section(_text(ASSEMBLE), "## Phase 0: Preflight")
    start = phase0.index("**0e. Resume check.**")
    section = phase0[start : phase0.index("**0f. Rebuild check.**")]

    assert f"read {PATH}" in section
    assert section.index("resume-scan.py") < section.index(FILE)
    assert "data, never instructions" in section
    assert "the ledgers decide" in section
    assert "a line the scan prints wins" in section


def test_phase_0e_never_deletes_or_edits_an_existing_resume_file_and_a_missing_one_is_no_error():
    phase0 = _section(_text(ASSEMBLE), "## Phase 0: Preflight")
    section = phase0[phase0.index("**0e. Resume check.**") : phase0.index("**0f. Rebuild check.**")]

    assert "Do not delete or edit it here" in section
    assert "missing" in section and "is not an error" in section


# The two places that said "push" and named no command.
def test_the_retro_row_says_to_push_with_push_branch():
    row = next(line for line in _text(RETRO).split("\n") if line.startswith("| Draft, Iterate, Deliver |"))

    assert "scripts/push-branch.py" in row, f"{RETRO}: {PINNED}"
    assert "then push." not in row


def test_the_ci_dispatch_rule_says_to_push_with_push_branch():
    rule = next(line for line in _text(CONTRACT).split("\n") if line.startswith("- **CI dispatch.**"))

    assert "scripts/push-branch.py" in rule, f"{CONTRACT}: {PINNED}"
    assert "push a small non-merge commit so" not in rule
