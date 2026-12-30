"""The `pattern-primer` contract, and the list and object rules the validator needs to check it.

Contract: `validate-handoff.py --contract pattern-primer <handoff.json>`. The primer hands back up to 3 plays
(each with a name, a score, a risk, Before bullets as `guard`, During signals as `watch`, After bullets as
`proof` and a fallback), the signals it raised with the task's words as evidence, up to 2 runners-up, and the
flag `unmatched`. `unmatched: true` is a valid answer: it means no signal had evidence, so it needs no
play, no signals and no runners-up, and a handoff that mixes it with plays is refused. A handoff with
`unmatched: false` needs at least one play. The contract is named `pattern-primer` with `version` 1, the way
`panel-verdict` is: the dotted name `pattern-primer.v1` does not fit the validator's contract-name pattern
(letters, digits and hyphens), and the pattern is not widened. Errors are one line each, a path such as
`plays[0].guard[1]`, and nothing a worker wrote is shown unescaped.
"""

from __future__ import annotations

import functools
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

from aididit._pack import PACK_DIR
from tests.pack import primer_index as index

SCRIPT = PACK_DIR / "scripts" / "validate-handoff.py"


@functools.cache
def _load() -> ModuleType:
    """Load the hyphenated script under the package's namespace: coverage matches `aididit` by module name."""
    spec = importlib.util.spec_from_file_location("aididit.pack.scripts.validate_handoff", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def play(**changes) -> dict:
    """A valid play, with `changes` applied; a value of None removes the field."""
    base = {
        "name": "fence-the-risk",
        "score": 5,
        "risk": "One missed check reaches something that cannot be undone.",
        "guard": ["List the failures that would hurt.", "Guard each with two layers."],
        "watch": ["One check standing alone between the work and the harm."],
        "proof": ["Did every layer run?"],
        "fallback": "Stop the action and roll back first.",
    }
    return {key: value for key, value in {**base, **changes}.items() if value is not None}


def primer(**changes) -> dict:
    """A valid primer handoff with one play, with `changes` applied; a value of None removes the field."""
    base = {
        "contract": "pattern-primer",
        "version": 1,
        "task": "Add a retry to the upload step",
        "size": "medium",
        "size_source": "estimated",
        "station": "draft",
        "signals": [{"name": "irreversible", "evidence": '"the upload overwrites the file"'}],
        "plays": [play()],
        "runners_up": [{"name": "plan-for-failure", "score": 3}],
        "unmatched": False,
    }
    return {key: value for key, value in {**base, **changes}.items() if value is not None}


def unmatched(**changes) -> dict:
    return primer(**{"signals": [], "plays": [], "runners_up": [], "unmatched": True, **changes})


def check(tmp_path: Path, handoff, capsys, contract: str = "pattern-primer") -> tuple[int, list[str], str]:
    path = tmp_path / "handoff.json"
    path.write_text(json.dumps(handoff), encoding="utf-8")
    code = _load().main(["--contract", contract, str(path), "--root", str(tmp_path)])
    captured = capsys.readouterr()
    return code, captured.out.splitlines(), captured.err


# -- the contract is versioned and named the way panel-verdict is  -----------------------------------------
def test_the_contract_is_named_pattern_primer_with_version_1():
    contract = _load().load_contract("pattern-primer")

    assert (contract["name"], contract["version"]) == ("pattern-primer", 1)


def test_the_dotted_name_is_not_a_contract_name_and_the_pattern_is_not_widened(tmp_path, capsys):
    code, out, err = check(tmp_path, primer(), capsys, contract="pattern-primer.v1")

    assert (code, out) == (2, [])
    assert "no such contract: pattern-primer.v1" in err
    assert _load().CONTRACT_NAME.pattern == "[a-z][a-z0-9-]*"


# -- up to 3 plays  ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("count", [1, 2, 3])
def test_a_primer_with_one_two_or_three_plays_passes(tmp_path, capsys, count):
    plays = [play(name=f"play-{n}") for n in range(count)]

    code, out, err = check(tmp_path, primer(plays=plays), capsys)

    assert (code, out) == (0, [])
    assert "HANDOFFCHECK contract=pattern-primer version=1 result=ok errors=0" in err


def test_four_plays_are_refused_because_the_limit_is_three(tmp_path, capsys):
    plays = [play(name=f"play-{n}") for n in range(4)]

    code, out, _ = check(tmp_path, primer(plays=plays), capsys)

    assert (code, out) == (1, ["plays: too many items: 4 (at most 3)"])


def test_more_than_two_runners_up_are_refused(tmp_path, capsys):
    runners = [{"name": f"play-{n}", "score": 2} for n in range(3)]

    assert check(tmp_path, primer(runners_up=runners), capsys)[1] == [
        "runners_up: too many items: 3 (at most 2)"
    ]


# -- unmatched is a valid answer  --------------------------------------------------------------------------
def test_unmatched_is_accepted_as_the_whole_answer(tmp_path, capsys):
    assert check(tmp_path, unmatched(), capsys)[:2] == (0, [])


def test_unmatched_mixed_with_plays_is_refused(tmp_path, capsys):
    code, out, _ = check(tmp_path, primer(unmatched=True, signals=[], runners_up=[]), capsys)

    assert (code, out) == (1, ["plays: must be empty when unmatched is true"])


def test_unmatched_mixed_with_signals_or_runners_up_is_refused_for_each(tmp_path, capsys):
    handoff = unmatched(signals=primer()["signals"], runners_up=primer()["runners_up"])

    assert check(tmp_path, handoff, capsys)[1] == [
        "signals: must be empty when unmatched is true",
        "runners_up: must be empty when unmatched is true",
    ]


def test_no_plays_without_unmatched_is_refused(tmp_path, capsys):
    code, out, _ = check(tmp_path, primer(plays=[], runners_up=[]), capsys)

    assert (code, out) == (1, ["plays: needs at least one item when unmatched is false"])


# -- a malformed handoff is refused with exact lines  ------------------------------------------------------
def test_a_missing_field_is_named(tmp_path, capsys):
    assert check(tmp_path, primer(task=None), capsys)[:2] == (1, ["task: required field is missing"])


def test_a_wrong_type_is_named_and_the_rules_that_need_the_list_wait(tmp_path, capsys):
    assert check(tmp_path, primer(plays="fence-the-risk"), capsys)[:2] == (
        1,
        ["plays: expected list, got string"],
    )


def test_a_field_the_contract_does_not_define_is_refused(tmp_path, capsys):
    assert check(tmp_path, primer(extra="x"), capsys)[:2] == (1, ["extra: unexpected field"])


def test_a_handoff_that_is_not_an_object_is_refused(tmp_path, capsys):
    assert check(tmp_path, ["plays"], capsys)[:2] == (1, ["$: expected object, got list"])


def test_a_play_without_before_bullets_is_refused_whether_missing_empty_or_not_a_list(tmp_path, capsys):
    assert check(tmp_path, primer(plays=[play(guard=None)]), capsys)[1] == [
        "plays[0].guard: required field is missing"
    ]
    assert check(tmp_path, primer(plays=[play(guard=[])]), capsys)[1] == [
        "plays[0].guard: too few items: 0 (at least 1)"
    ]
    assert check(tmp_path, primer(plays=[play(guard="be careful")]), capsys)[1] == [
        "plays[0].guard: expected list, got string"
    ]


def test_every_bullet_is_a_non_empty_string(tmp_path, capsys):
    plays = [play(guard=["List the failures.", 7], watch=["  "])]

    assert check(tmp_path, primer(plays=plays), capsys)[1] == [
        "plays[0].guard[1]: expected string, got integer",
        "plays[0].watch[0]: must not be empty",
    ]


def test_a_play_that_is_not_an_object_or_has_the_wrong_types_is_named_by_its_place(tmp_path, capsys):
    plays = [play(), "fence-the-risk", play(score="five", risk=None)]

    assert check(tmp_path, primer(plays=plays), capsys)[1] == [
        "plays[1]: expected object, got string",
        "plays[2].score: expected integer, got string",
        "plays[2].risk: required field is missing",
    ]


def test_a_signal_is_a_known_name_with_the_tasks_words_as_evidence(tmp_path, capsys):
    signals = [{"name": "bogus", "evidence": ""}, {"name": "options"}]
    known = ", ".join(index.SIGNALS)

    assert check(tmp_path, primer(signals=signals), capsys)[1] == [
        f'signals[0].name: "bogus" is not one of: {known}',
        "signals[0].evidence: must not be empty",
        "signals[1].evidence: required field is missing",
    ]


def test_the_size_and_the_station_are_one_of_the_known_values(tmp_path, capsys):
    out = check(tmp_path, primer(size="huge", size_source="guessed", station="deploy"), capsys)[1]

    assert out == [
        'size: "huge" is not one of: small, medium, large',
        'size_source: "guessed" is not one of: given, estimated',
        f'station: "deploy" is not one of: {", ".join(index.STATIONS)}',
    ]


def test_the_contract_and_version_fields_must_match_the_contract(tmp_path, capsys):
    out = check(tmp_path, primer(contract="pattern-primer.v1", version=2), capsys)[1]

    assert out == [
        'contract: expected "pattern-primer", got "pattern-primer.v1"',
        "version: expected 1, got 2",
    ]


# -- nothing a worker wrote is shown raw  ------------------------------------------------------------------
def test_a_hostile_key_inside_a_play_is_shown_escaped_on_one_line(tmp_path, capsys):
    hostile = "<b>" + chr(0x202E) + "x"

    code, out, _ = check(tmp_path, primer(plays=[play(**{hostile: "y"})]), capsys)

    assert (code, out) == (1, ["plays[0].\\x3cb\\x3e\\u202ex: unexpected field"])


def test_a_tag_character_in_a_value_is_shown_escaped(tmp_path, capsys):
    code, out, _ = check(tmp_path, primer(size="medium" + chr(0xE0041)), capsys)

    assert (code, out) == (1, ['size: "medium\\U000e0041" is not one of: small, medium, large'])


def test_a_hidden_character_in_a_top_level_key_is_shown_escaped(tmp_path, capsys):
    out = check(tmp_path, primer(**{"a" + chr(0x200B) + "b": 1}), capsys)[1]

    assert out == ["a\\u200bb: unexpected field"]


# -- the list and object rules, on small contracts of their own  -------------------------------------------
def contract(**fields) -> dict:
    return {"name": "small", "version": 1, "fields": fields}


def run(handoff, small: dict) -> list[str]:
    return _load().validate(handoff, small, Path("."))


def test_a_list_without_an_item_rule_or_a_limit_accepts_any_items():
    small = contract(tags={"type": "list", "required": True})

    assert run({"tags": [1, "a", None]}, small) == []


def test_a_list_limit_applies_on_each_side_and_an_item_rule_to_each_item():
    small = contract(
        tags={"type": "list", "required": True, "min_items": 1, "max_items": 2, "items": {"type": "string"}}
    )

    assert run({"tags": []}, small) == ["tags: too few items: 0 (at least 1)"]
    assert run({"tags": ["a", "b", "c"]}, small) == ["tags: too many items: 3 (at most 2)"]
    assert run({"tags": ["a", 2]}, small) == ["tags[1]: expected string, got integer"]
    assert run({"tags": ["a", "b"]}, small) == []


def test_an_object_without_a_field_list_accepts_any_keys_and_with_one_checks_each_key():
    loose = contract(note={"type": "object", "required": True})
    strict = contract(
        note={
            "type": "object",
            "required": True,
            "fields": {"n": {"type": "integer", "required": True}, "s": {"type": "string"}},
        }
    )

    assert run({"note": {"anything": 1}}, loose) == []
    assert run({"note": {"s": "x"}}, strict) == ["note.n: required field is missing"]
    assert run({"note": {"n": 1, "s": 2}}, strict) == ["note.s: expected string, got integer"]
    assert run({"note": {"n": 1, "z": 2}}, strict) == ["note.z: unexpected field"]
    assert run({"note": {"n": 1}}, strict) == []


def test_a_rule_waits_when_its_flag_is_missing_or_another_type_or_its_target_is_not_a_list():
    small = contract(
        flag={"type": "boolean"},
        items={"type": "list"},
    )
    small["rules"] = [
        {
            "when": {"field": "flag", "equals": True},
            "then": {"field": "items", "max_items": 0},
            "error": "must be empty",
        }
    ]

    assert run({"items": [1]}, small) == []
    assert run({"flag": False, "items": [1]}, small) == []
    assert run({"flag": True, "items": "x"}, small) == ["items: expected list, got string"]
    assert run({"flag": True, "items": [1]}, small) == ["items: must be empty"]
    assert run({"flag": True, "items": []}, small) == []


def test_a_rule_compares_a_string_flag_and_does_not_read_a_number_as_a_boolean():
    small = contract(kind={"type": "string"}, flag={"type": "integer"}, items={"type": "list"})
    small["rules"] = [
        {
            "when": {"field": "kind", "equals": "a"},
            "then": {"field": "items", "min_items": 1},
            "error": "needs one",
        },
        {
            "when": {"field": "flag", "equals": True},
            "then": {"field": "items", "min_items": 1},
            "error": "never",
        },
    ]

    assert run({"kind": "a", "items": []}, small) == ["items: needs one"]
    assert run({"kind": "b", "items": []}, small) == []
    assert run({"flag": 1, "items": []}, small) == []


def test_the_existing_contract_has_no_rules_and_its_errors_are_unchanged():
    panel = _load().load_contract("panel-verdict")

    assert "rules" not in panel
    assert run({"contract": "panel-verdict"}, panel)[0] == "version: required field is missing"
