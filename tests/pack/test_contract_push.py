"""Feature: Iterate's prompts tell the agent to save each finished task off the machine.

`scripts/push-branch.py` and `scripts/resume-point.py` do the work (their own tests). These tests keep
the prompts, the lane contract, the config template, the README and the guide in agreement with the
scripts, so a renamed exit code, ledger entry or setting fails here instead of leaving a lane
unsaved or a gate off.

Acceptance criteria
- Given a task is finished and committed, when Iterate moves on, then the prompts say it pushes first.
- Given the machine was lost, when Iterate starts on a fresh clone, then Step 0 recovers the branch
  from the remote and reads the checkboxes.
- Given a push fails, when Iterate reads the exit code, then every code the script returns has a
  documented action, and a diverged remote means stop and ask, never force, never merge.
- Given a project configures no gate, when the template ships, then pushes are off until it says so.
- Given a pre-PR push, when a reader asks what it costs, then the guide says how to work it out.
"""

from __future__ import annotations

import importlib.util
import re

import yaml

from aididit._pack import PACK_DIR

ITERATE = "stages/iterate/speckit.aididit.iterate.md"
CONTRACT = "shared/lane-contract.md"
CONFIG = "aididit-config.template.yml"
README = PACK_DIR.parents[2] / "README.md"
GUIDE = PACK_DIR.parents[2] / "docs" / "board-and-lanes.md"
PUSH_CALL = re.compile(r"python \.specify/extensions/aididit/scripts/push-branch\.py --ledger \S+")
POINT_CALL = re.compile(r"python \.specify/extensions/aididit/scripts/resume-point\.py --tasks \S+")
KINDS = ("PUSHED", "PUSHFAIL", "PUSHREJECTED", "PUSHBLOCKED", "PUSHREFUSED")
KEYS = ("push.gates", "push.allow_ungated", "push.gate_timeout_seconds")


def _text(rel: str) -> str:
    return (PACK_DIR / rel).read_text(encoding="utf-8")


def _script(name: str):
    spec = importlib.util.spec_from_file_location(
        f"aididit.pack.scripts.{name}", PACK_DIR / f"scripts/{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    level = heading.split(" ", 1)[0]
    following = re.search(rf"^{level} ", text[start + len(heading) :], re.M)
    end = start + len(heading) + following.start() if following else len(text)
    return text[start:end]


def test_a_fresh_clone_recovers_the_branch_and_reads_the_checkboxes_from_the_remote():
    step0 = _section(_text(ITERATE), "## Step 0 — Prerequisites and Context")

    assert "git ls-remote --heads origin" in step0
    assert "--track origin/" in step0
    assert POINT_CALL.search(step0), "Step 0 must show how to call resume-point.py"
    assert "no handoff note is needed" in step0


def test_iterate_pushes_once_before_the_first_task_so_drafts_artifacts_are_saved():
    phase1 = _section(_text(ITERATE), "## Phase 1 — Test-Driven Implementation")

    assert "Before the first task" in phase1
    assert "Draft" in phase1.split("Before the first task", 1)[1].split("\n", 1)[0]


def test_every_finished_task_ends_with_a_push_and_a_task_is_not_finished_until_it_is_pushed():
    phase1 = _section(_text(ITERATE), "## Phase 1 — Test-Driven Implementation")

    assert re.search(r"^6\. \*\*Push", phase1, re.M)
    assert "not when it is committed" in phase1
    assert PUSH_CALL.search(phase1), "Phase 1 must show how to call push-branch.py"


def test_every_exit_code_the_push_script_returns_has_a_documented_action():
    section = _section(_text(ITERATE), "### Pushing after each task")

    for code in _script("push-branch").EXIT_MEANINGS:
        assert re.search(rf"^\| `{code}` \|", section, re.M), (
            f"the push section must say what to do on exit {code}"
        )


def test_a_diverged_or_unrecognised_failure_means_stop_and_ask_never_force_never_merge():
    section = _section(_text(ITERATE), "### Pushing after each task")

    row = next(line for line in section.splitlines() if line.startswith("| `3` |")).casefold()
    assert "stop and ask" in row
    assert "never force" in row
    assert "never merge" in row


def test_an_unreachable_remote_is_recorded_and_the_lane_keeps_working():
    section = _section(_text(ITERATE), "### Pushing after each task")

    assert "PUSHFAIL" in section
    assert "the next push carries it" in section.casefold()


def test_a_missing_gate_and_a_failing_gate_are_hard_halts_and_the_opt_out_is_named():
    section = _section(_text(ITERATE), "### Pushing after each task")

    assert "hard halt" in section.casefold()
    assert "push.allow_ungated" in section
    assert "gate=none" in section
    assert "the pack's secret scan" in section


def test_the_default_branch_is_never_pushed_by_iterate():
    section = _section(_text(ITERATE), "### Pushing after each task")

    assert "default branch" in section
    assert "detached" in section


def test_phase_3_pushes_in_strict_mode_because_the_pr_cannot_open_without_it():
    phase3 = _section(_text(ITERATE), "## Phase 3 — Push and Open the PR")

    assert re.search(r"push-branch\.py --ledger \S+ --strict", phase3)
    assert "exit `5`" in phase3


def test_the_failure_modes_and_the_self_check_cover_the_push():
    text = _text(ITERATE)
    failures = _section(text, "## Failure Modes")
    check = _section(text, "## Self-Check Before Handoff")

    assert "push-branch.py` exits `3`" in failures and "push-branch.py` exits `4`" in failures
    assert "Every finished task was pushed" in check


def test_the_lane_contract_lists_the_push_entries_and_says_the_scan_ignores_them():
    section = _section(_text(CONTRACT), "## 3. The lane ledger")

    for kind in KINDS:
        assert f"`{kind}`" in section, f"section 3 must name the {kind} entry"
    assert "resume scan ignores them" in section
    assert "gate=none" in section


def test_the_template_ships_with_no_gate_and_the_opt_out_off():
    text = _text(CONFIG)
    config = yaml.safe_load(text)["push"]
    push = _script("push-branch")

    assert config["gates"] == [] and config["allow_ungated"] is False
    assert config["gate_timeout_seconds"] == push.DEFAULT_TIMEOUT
    assert push.push_config(text) == push.PushConfig([], False, push.DEFAULT_TIMEOUT)
    assert "gitleaks" in text and "ONE line" in text


def test_the_readme_lists_each_push_setting_with_the_template_default():
    rows = {line for line in README.read_text(encoding="utf-8").splitlines() if line.startswith("| `push.")}
    template = yaml.safe_load(_text(CONFIG))["push"]

    defaults = (template["gates"], template["allow_ungated"], template["gate_timeout_seconds"])
    for key, default in zip(KEYS, defaults, strict=True):
        row = next((row for row in rows if f"`{key}`" in row), None)
        assert row is not None, f"the README must list {key}"
        assert f"`{str(default).lower() if isinstance(default, bool) else default}`" in row


def test_the_guide_says_how_to_work_out_what_a_pre_pr_push_costs_without_naming_a_repository():
    guide = GUIDE.read_text(encoding="utf-8")
    section = _section(guide, "## 💾 Saving Work Off the Machine")

    assert "`on:`" in section and "pull_request" in section
    assert "pushes per story" in section and "minutes per run" in section
    assert "http" not in section and "github.com" not in section


def test_iterate_says_gates_are_told_the_range_and_that_git_calls_are_timed_out():
    section = _section(_text(ITERATE), "### Pushing after each task")

    assert "`AIDIDIT_PUSH_RANGE`" in section and "`{range}`" in section
    assert "--push-timeout" in section and "300 s" in section and "30 s" in section
    assert "git itself did not answer" in section


def test_the_template_shows_a_gate_that_scans_only_the_range_being_pushed():
    text = _text(CONFIG)

    assert "AIDIDIT_PUSH_RANGE" in text and "{range}" in text
    assert "--log-opts={range}" in text
    assert "[Unverified" in text
    assert yaml.safe_load(text)["push"]["gates"] == []


def test_the_template_and_the_readme_show_a_gate_that_carries_its_own_name():
    template = _text(CONFIG)
    row = next(line for line in README.read_text(encoding="utf-8").splitlines() if "`push.gates`" in line)

    assert '{"name": "secret-scan", "argv": ["python", "scripts/scan.py"]}' in template
    assert "gate=python" in template and "first 40 characters" in template
    assert '{"name": ..., "argv": [...]}' in row
    assert yaml.safe_load(template)["push"]["gates"] == []
    assert _script("push-branch").push_config(template).gates == []


def test_the_lane_contract_says_every_ledger_value_from_outside_is_reduced_to_safe_characters():
    entries = _section(_text(CONTRACT), "### Entry lines")

    assert "**One line, safe fields.**" in entries
    assert "`A-Z a-z 0-9 . _ / + : @ -`" in entries
    assert "with one shared function" in entries
    assert "cuts it to 100 characters (a gate's name to 40)" in entries
    assert "the real branch name (`HEAD` only for a detached HEAD" in entries
    assert "`^[a-z0-9][a-z0-9-]{0,62}$`" in entries


def test_the_guide_says_a_gate_can_be_named_and_that_ledger_names_are_made_safe():
    section = _section(GUIDE.read_text(encoding="utf-8"), "## 💾 Saving Work Off the Machine")

    assert '{"name": "secret-scan", "argv": [...]}' in section
    assert "recorded under that name" in section
    assert "A refused push records the real branch name" in section
    assert "can never add a line" in section
