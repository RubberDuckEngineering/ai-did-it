"""Feature: the pack tells the orchestrator what to do with what the resume scan finds.

`scripts/resume-scan.py` decides which lanes need attention (tests/pack/test_resume_scan.py). The
prompts decide what Assemble does about each one, and every link must write the entries the scan
reads. These tests keep the prose and the script in agreement, so a renamed action or entry kind
fails here instead of leaving a lane silently un-resumed.

Acceptance criteria
- Given the entry kinds the scan reads, when a link writes its ledger, then the lane contract
  defines every one of them, and every link writes START as its first action.
- Given the actions the scan prints, when Assemble starts a run, then Phase 0 names each action and
  what to do with it, and invokes the shipped scan.
- Given lanes to resume, when the runner starts them, then it relaunches from the same prompt file, in
  batches that never exceed the lane cap, and waits for each batch's first entries.
- Given a link cut off twice, when Assemble starts, then the prompts say to stop and ask.
- Given lanes were resumed, when Assemble reports, then the report and the resume file name them.
- Given the batch size is a setting, when the config is read, then the template and the README
  agree on its default.
"""

from __future__ import annotations

import importlib.util
import re

import yaml

from aididit._pack import PACK_DIR

ASSEMBLE = "stages/assemble/speckit.aididit.assemble.md"
CONTRACT = "shared/lane-contract.md"
RUNNER = "shared/lane-runner.md"
SCAN = "scripts/resume-scan.py"
CONFIG = "aididit-config.template.yml"
README = PACK_DIR.parents[2] / "README.md"
INVOCATION = re.compile(r"python \.specify/extensions/aididit/scripts/resume-scan\.py")
KEY = "lanes.resume_batch_size"


def _text(rel: str) -> str:
    return (PACK_DIR / rel).read_text(encoding="utf-8")


def _scan():
    spec = importlib.util.spec_from_file_location("aididit.pack.scripts.resume_scan", PACK_DIR / SCAN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    following = text.find("\n## ", start + len(heading))
    return text[start : following if following != -1 else len(text)]


def test_the_lane_contract_defines_every_entry_kind_the_scan_reads():
    section = _section(_text(CONTRACT), "## 3. The lane ledger")

    assert "### Entry lines" in section
    for kind in _scan().KINDS:
        assert f"`{kind}`" in section, f"section 3 must define the {kind} entry"
    assert "key=value" in section


def test_every_link_writes_start_first_and_finish_at_the_transition():
    contract = _text(CONTRACT)
    transition = _section(contract, "## 2. Link-to-link transition")

    assert "append a `START` entry" in transition
    assert "first action" in transition
    assert "`FINISH`" in transition


def test_the_runner_records_every_launch_with_a_spawned_entry_in_every_mode():
    runner = _text(RUNNER)
    steps = _section(runner, "## Step by step, at every link boundary")

    assert "`SPAWNED`" in steps
    assert "pid=inline" in runner


def test_assemble_checks_for_cut_off_lanes_before_it_claims_new_work():
    text = _text(ASSEMBLE)
    phase0 = _section(text, "## Phase 0: Preflight")

    assert "**0e. Resume check.**" in phase0
    assert phase0.index("**0e. Resume check.**") > phase0.index("**0b. Tooling and connectivity**")
    assert "before Phase 1 claims any new item" in phase0
    assert INVOCATION.search(phase0), "Phase 0 must show how to call the shipped scan"
    assert "--batch-size" in phase0 and "--max-parallel" in phase0


def test_assemble_says_what_to_do_with_every_action_the_scan_prints():
    phase0 = _section(_text(ASSEMBLE), "## Phase 0: Preflight")
    scan = _scan()

    for action in scan.ACTIONS:
        assert re.search(rf"^\| `{re.escape(action)} <lane>", phase0, re.M), (
            f"Phase 0 must say what to do with {action}"
        )


def test_a_link_cut_off_twice_is_asked_about_never_retried():
    phase0 = _section(_text(ASSEMBLE), "## Phase 0: Preflight")

    assert "cut off twice" in phase0
    assert re.search(r"`ASKED[ `]", phase0)
    assert "never retry" in phase0.casefold()


def test_the_next_link_is_launched_exactly_once():
    phase0 = _section(_text(ASSEMBLE), "## Phase 0: Preflight")

    assert "exactly once" in phase0
    assert "before anything else" in phase0 and "`SPAWNED`" in phase0


def test_the_runner_resumes_from_the_same_prompt_file_in_bounded_batches():
    section = _section(_text(RUNNER), "## Resuming after a restart")

    assert "same prompt file" in section
    assert KEY in section
    assert "`lanes.max_parallel`" in section
    assert "its own `START` entry" in section
    assert "10 minutes" in section
    assert "starts no further batch" in section.casefold() or "start no further batch" in section.casefold()


def test_the_report_and_the_resume_file_name_the_lanes_that_were_resumed():
    text = _text(ASSEMBLE)
    report = _section(text, "## Phase 4: Aggregate report")
    resume_file = _section(text, "## Orchestrator resume file (always on)")

    assert "Resumed" in report and "what was redone" in report.casefold()
    assert "Resumed this run" in resume_file


def test_the_batch_size_is_a_config_key_with_one_default_in_the_template_and_the_readme():
    config = yaml.safe_load(_text(CONFIG))
    default = config["lanes"]["resume_batch_size"]
    row = next(line for line in README.read_text(encoding="utf-8").splitlines() if f"`{KEY}`" in line)

    assert isinstance(default, int) and 1 <= default <= config["lanes"]["max_parallel"]
    assert f"`{default}`" in row
    assert KEY in _text(ASSEMBLE)


def test_the_lane_contract_records_the_boot_marker_and_distrusts_an_entry_without_one():
    section = _section(_text(CONTRACT), "## 3. The lane ledger")

    assert "boot=<boot marker>" in section
    assert "--boot-id" in section
    assert "no `boot=`" in section and "not running" in section


def test_the_runner_writes_the_boot_marker_with_every_spawned_entry():
    steps = _section(_text(RUNNER), "## Step by step, at every link boundary")

    assert "boot=$(python .specify/extensions/aididit/scripts/resume-scan.py --boot-id)" in steps
    assert "without it is treated as not running" in steps


def test_assemble_writes_the_start_marker_before_it_scans_again():
    phase0 = _section(_text(ASSEMBLE), "## Phase 0: Preflight")

    assert "before you run the scan again" in phase0
    assert "keeps `NEXT` from printing twice" in phase0
