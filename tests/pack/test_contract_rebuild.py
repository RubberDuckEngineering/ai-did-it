"""Feature: the pack tells Assemble when to look for lanes a lost box left on the remote.

`scripts/rebuild-lanes.py` decides what each remote branch is (tests/pack/test_rebuild_lanes.py) and the scan
reads the `REBUILT` entry it writes (tests/pack/test_resume_scan_rebuilt.py). The Assemble prompt decides
when the script runs and what each line means, and the lane contract and guide say what a rebuild does and
does not do. These tests keep them in agreement, so a renamed flag or line kind fails here instead of leaving
a lane unrestarted, or a crash branch treated as one.

Acceptance criteria
- Given the command Assemble shows, when its flags are read, then the script accepts every one.
- Given every kind of line the script prints, when Assemble's table is read, then each has an action.
- Given the contract, when a rebuild is described, then it is opt-in, read-only on the remote, local only,
  invents no history, treats a crash branch as never a lane, and gives a rebuilt lane no allowed paths.
- Given the guide, when it is read, then it says what is lost, what is listed, and the two limits.
"""

from __future__ import annotations

import importlib.util
import re
import shlex

from aididit._pack import PACK_DIR

ASSEMBLE = "stages/assemble/speckit.aididit.assemble.md"
CONTRACT = "shared/lane-contract.md"
GUIDE = PACK_DIR.parents[2] / "docs" / "board-and-lanes.md"
COMMAND = re.compile(r"python \.specify/extensions/aididit/scripts/rebuild-lanes\.py ([^\n`]+)")


def _text(rel: str) -> str:
    return (PACK_DIR / rel).read_text(encoding="utf-8")


def _script():
    spec = importlib.util.spec_from_file_location(
        "aididit.pack.scripts.rebuild_lanes", PACK_DIR / "scripts/rebuild-lanes.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    level = heading.split(" ", 1)[0]
    following = re.search(rf"^{level} ", text[start + len(heading) :], re.M)
    return text[start : start + len(heading) + following.start()] if following else text[start:]


def _phase0f() -> str:
    text = _text(ASSEMBLE)
    start = text.index("**0f. Rebuild check.**")
    return text[start : text.index('> Status: "Preflight green', start)]


def test_the_command_assemble_shows_uses_flags_the_script_accepts():
    [match] = COMMAND.findall(_phase0f())

    parsed = _script()._parser().parse_args(shlex.split(re.sub(r"<[^>]+>", "x", match)))

    assert parsed.default_branch and parsed.items and parsed.prs and parsed.rebuild is False


def test_phase_0f_runs_after_the_resume_check_and_before_the_preflight_is_green():
    text = _text(ASSEMBLE)

    assert text.index("**0e. Resume check.**") < text.index("**0f. Rebuild check.**")
    assert text.index("**0f. Rebuild check.**") < text.index('> Status: "Preflight green')
    assert "`rebuild:yes`" in _section(text, "## Phase 0: Preflight")
    assert "`rebuild:yes` (Phase 0f)" in text, "the input guard accepts it"


def test_assemble_says_what_to_do_with_every_kind_of_line_the_script_prints():
    phase = _phase0f()

    for kind in ("LANE", "HAS-PR", "FINISHED", "KNOWN", "PR-UNKNOWN", "CRASH", "UNPLACED", "SKIPPED", "NOTE"):
        assert f"`{kind}" in phase, kind
    assert "never a lane" in phase and "nothing is rebuilt on a guess" in phase
    assert "Exit 3 (`STOP remote-unreachable`" in phase and "`STOP git-timeout call=<name>`" in phase


def test_phase_0f_asks_the_pr_list_with_the_limit_the_script_checks_and_writes_nothing_without_the_ask():
    phase = _phase0f()

    assert "gh pr list --state all --json headRefName,number,state --limit 500" in phase
    assert _script().DEFAULT_PR_LIMIT == 500
    assert "adding `--rebuild` only for `rebuild:yes`" in phase
    assert "it writes only when the input says `rebuild:yes`" in phase


def test_after_a_rebuild_assemble_makes_the_worktree_composes_the_prompt_and_scans_again():
    phase = _phase0f()

    assert "git worktree add <path> --track -b <branch> origin/<branch>" in phase
    assert "compose `iterate.prompt.md`" in phase and "`NEXT <lane> iterate`" in phase
    assert "run the scan from 0e once more" in phase


def test_the_report_lists_rebuilt_lanes_and_what_was_left_alone():
    report = _section(_text(ASSEMBLE), "## Phase 4: Aggregate report")

    assert "**Rebuilt this run.**" in report
    assert "`CRASH`, `UNPLACED`, `FINISHED`, `PR-UNKNOWN`" in report
    assert "no allowed paths until a person fills them in" in report


def test_the_lane_contract_describes_a_rebuild_as_opt_in_read_only_and_without_invented_history():
    section = _section(_text(CONTRACT), "### Rebuilding lanes after a lost box")

    assert "rebuilds only when asked (`rebuild:yes`)" in section
    assert "read-only on the remote" in section and "never" not in section.split("read-only")[0]
    assert "push, delete or rename a remote branch" in section
    assert "no `START`, no `FINISH`, no history it cannot know" in section
    assert "`allowed paths:` is empty, so a later crash stops with `no-areas`" in section
    assert "A `crash/*` branch is listed for the human and never a lane" in section
    assert "may have been cut off, so no branch's PR state is then known" in section
    assert "commits nothing" in section


def test_the_guide_says_what_is_lost_what_is_listed_and_the_two_limits():
    section = _section(GUIDE.read_text(encoding="utf-8"), "## 🧭 A Lost Box")

    for kind in ("`LANE`", "`HAS-PR`", "`CRASH`", "`UNPLACED`", "`PR-UNKNOWN`"):
        assert kind in section
    assert "By default it only lists." in section and "`rebuild:yes`" in section
    assert "**no allowed paths**" in section
    assert "the board file is lost" in section and "--limit 500" in section
    assert "https://" not in section and "github.com" not in section


def test_the_script_never_runs_gh_or_a_command_that_could_change_the_remote():
    source = (PACK_DIR / "scripts/rebuild-lanes.py").read_text(encoding="utf-8")
    subcommands = set(re.findall(r'_git\(\s*run,\s*[\w.]+,\s*"([a-z-]+)"', source))

    assert subcommands == {"rev-parse", "fetch", "show", "for-each-ref", "diff"}
    assert '"gh"' not in source and "subprocess.run(" not in source.replace(
        "run: Callable = subprocess.run", ""
    )
