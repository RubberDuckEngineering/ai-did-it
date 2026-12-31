"""Feature: a pack script that prints worker text cannot skip the shared escape without a test failing.

Acceptance criterion
- Given a new pack script that prints worker text, when it is reviewed, then a test fails if it bypasses the
  shared helper (`neutralise`, in `push-branch.py`).

What this guard does, and what it cannot do. Telling by code whether a print argument "came from a worker" is
not decidable, so the guard asks a reviewer to say it, in one registry, and then checks what can be checked:

1. Every `scripts/*.py` file is in the registry below, as one of: `home` (defines the escape), `shared`
   (prints worker text and gets the escape from the home), `fixed` (prints only fixed words, rule names or
   values a pattern checked, with the reason written down). A new script fails here until someone classifies
   it, which puts the question in front of the reviewer.
2. A `shared` script's `neutralise` is, at run time, the function of `push-branch.py` (not a local one), and
   the script calls it at least as often as it does today (a call removed from a print site drops the count).
3. No script but the home defines an escape of its own: no function named `neutralise`, `_escape` or
   `_escaped`, no `ESCAPED_*` table, no `unicodedata.category` call.
4. Each `shared` script names the test that probes it with a hostile value, and that test exists.

Limits: a script classified `fixed` that in fact prints worker text is not caught (the reason is the only
guard: read it in review); a `shared` script that prints one new field raw while still calling the helper
elsewhere is not caught by the count; only `scripts/*.py` is read, so the bash and PowerShell scripts (whose
own escape is pinned by their own rows) and `src/aididit/*.py` are not; the probe names are pinned, not run
here (the suite runs them).
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

import pytest

from aididit._pack import PACK_DIR

SCRIPTS = PACK_DIR / "scripts"
TESTS = Path(__file__).resolve().parent.parent
HOME = "push-branch"

# kind, then for `shared`: (the least number of `neutralise(` calls, the test file that probes it, the test),
# for `fixed`: why nothing it prints is worker text.
REGISTRY = {
    "push-branch": ("home", "defines the escape; its own refused-branch lines go through it"),
    "peek-lane": (
        "shared",
        1,
        "scripts/test_peek_lane.py",
        "test_27_tag_characters_that_spell_a_sentence_are_all_escaped",
    ),
    "summarise-lanes": (
        "shared",
        1,
        "scripts/test_summarise_lanes.py",
        "test_a_lane_folder_named_to_forge_a_line_is_shown_escaped_on_one_line",
    ),
    "validate-handoff": (
        "shared",
        14,
        "scripts/test_validate_handoff.py",
        "test_an_unexpected_top_level_key_is_shown_escaped_on_one_line",
    ),
    "set-aside": (
        "shared",
        13,
        "pack/test_set_aside_names.py",
        "test_a_file_named_with_tag_characters_and_a_bidi_override_is_shown_escaped",
    ),
    "resume-scan": (
        "shared",
        3,
        "pack/test_resume_scan.py",
        "test_a_lane_folder_name_is_shown_escaped_on_one_line_in_an_action",
    ),
    "rebuild-lanes": (
        "shared",
        11,
        "pack/test_rebuild_lanes.py",
        "test_a_remote_branch_name_is_shown_escaped_in_the_list_and_in_the_rebuilt_line",
    ),
    "emit-lane-event": (
        "fixed",
        "prints a rule name from a fixed set, a fixed text or an exception class name",
    ),
    "filter-lane-events": (
        "fixed",
        "prints rule names and counts; a line is written only after every field passed a fixed pattern",
    ),
    "record-incident": ("fixed", "prints a fixed rule text per field; the values are pattern-checked"),
    "score-handoffs": (
        "fixed",
        "prints a contract name and a version that a strict ASCII pattern matched, and counts",
    ),
    "resume-point": ("fixed", "prints a task id that matched T followed by digits, and two counts"),
    "verify-quote": (
        "fixed",
        "prints through json.dumps, which escapes every control and non-ASCII character",
    ),
}


def _tree(name: str) -> ast.Module:
    return ast.parse((SCRIPTS / f"{name}.py").read_text(encoding="utf-8"))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"aididit.pack.scripts.{name.replace('-', '_')}", SCRIPTS / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SHARED = [name for name, row in REGISTRY.items() if row[0] == "shared"]
OTHERS = [name for name in REGISTRY if name != HOME]


def test_every_script_is_classified_and_every_classified_script_exists():
    on_disk = sorted(path.stem for path in SCRIPTS.glob("*.py"))

    assert on_disk == sorted(REGISTRY), (
        "a new script must say whether it prints worker text: add it to REGISTRY"
    )


def test_every_classification_is_one_of_the_three_kinds_with_what_it_needs():
    assert sum(row[0] == "home" for row in REGISTRY.values()) == 1 and REGISTRY[HOME][0] == "home"
    for name, row in REGISTRY.items():
        assert row[0] in ("home", "shared", "fixed"), name
        if row[0] == "fixed":
            assert len(row) == 2 and len(row[1]) > 20, f"{name}: say why nothing it prints is worker text"
        if row[0] == "shared":
            assert len(row) == 4 and row[1] >= 1, name


def _calls_to_neutralise(name: str) -> int:
    return sum(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "neutralise"
        for node in ast.walk(_tree(name))
    )


@pytest.mark.parametrize("name", SHARED)
def test_a_shared_script_uses_the_function_of_the_home_and_calls_it(name):
    module = _load(name)

    assert Path(module.neutralise.__code__.co_filename).name == f"{HOME}.py", "it must not keep a copy"
    assert _calls_to_neutralise(name) >= REGISTRY[name][1], "a print site no longer goes through the helper"


@pytest.mark.parametrize("name", OTHERS)
def test_no_script_but_the_home_keeps_an_escape_of_its_own(name):
    names, calls = set(), []
    for node in ast.walk(_tree(name)):
        if isinstance(node, ast.FunctionDef):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            calls.append(node.func.attr)

    own = {"_escape", "_escaped", "ESCAPED_CODES", "ESCAPED_CATEGORIES"}
    assert not own & names, "the one escape lives in push-branch.py"
    assert "category" not in calls, "a Unicode-category escape belongs in push-branch.py"
    if REGISTRY[name][0] == "fixed":
        assert "neutralise" not in names, "a script that prints worker text is `shared`, not `fixed`"


@pytest.mark.parametrize("name", SHARED)
def test_a_shared_script_names_a_probe_that_exists(name):
    _, _, path, test = REGISTRY[name]
    tree = ast.parse((TESTS / path).read_text(encoding="utf-8"))

    assert test in {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}, (name, path)


def test_the_home_is_the_only_script_that_defines_neutralise():
    defining = [
        name
        for name in REGISTRY
        if "neutralise" in {n.name for n in ast.walk(_tree(name)) if isinstance(n, ast.FunctionDef)}
    ]

    assert defining == [HOME]
