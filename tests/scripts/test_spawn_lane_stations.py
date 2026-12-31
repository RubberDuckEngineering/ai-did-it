"""Per-station executor, model alias and escalation rule: the same rows run against both lane spawn scripts.

A station is a lane link (`ideate draft iterate deliver investigate tidy`) or the merge step. The config
(`.specify/extensions/aididit/aididit-config.yml`, read from the project root at every link start) may give
a station an executor (`inline`, `subagent`, `floor`), a model alias and an escalation rule. With none of
those sections the scripts behave exactly as before (the goldens of `test_spawn_lane_models` pin the
command line and the environment). Every row uses a fake child process and placeholder names; nothing
here touches a network.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.scripts.test_spawn_lane import BASH, SHELLS, _bash
from tests.scripts.test_spawn_lane_models import (
    GOLDEN_DIR,
    PIN_VARIABLES,
    args_of,
    env_of,
    fake_child,
    normalised,
    run,
    spawn,
    wait_for,
    write_config,
)

SPAWN_ONLY = pytest.mark.skipif(BASH is None or sys.platform == "win32", reason="POSIX detached spawn")
PINS = "model_pins:\n  floor-coder: pin-a\n  floor-alt: pin-b\n"
ENV_VARIABLES = ("AIDIDIT_EXECUTOR", "AIDIDIT_ESCALATE")
ALIAS_ENV = "model_env:\n  floor-coder.LOCAL_ENDPOINT_ALIAS: local-alias-a\n"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "prompt.md").write_text("Handoff: carry on.", encoding="utf-8")
    return tmp_path


@pytest.fixture
def child(project: Path) -> tuple[Path, Path]:
    capture = project / "child-capture.txt"
    return fake_child(project / "fake-child", capture), capture


def stations(
    station: str = "draft",
    *,
    executor: str | None = "floor",
    model: str | None = "floor-coder",
    escalate: str | None = "stop",
    pins: str = PINS,
    extra: str = "",
) -> str:
    """A config giving one station an executor, a model alias and an escalation rule."""
    parts = []
    if executor:
        parts.append(f"station_executors:\n  {station}: {executor}\n")
    if model:
        parts.append(f"station_models:\n  {station}: {model}\n")
    if escalate:
        parts.append(f"station_escalation:\n  {station}: {escalate}\n")
    parts += [pins, extra]
    return "".join(parts)


def nothing_started(project: Path, child: tuple[Path, Path]) -> bool:
    return not child[1].exists() and not (project / ".specify" / "aididit").exists()


def golden_of(shell) -> str:
    id_ = "bash" if shell is _bash else "pwsh"
    return (GOLDEN_DIR / f"spawn-lane-{id_}.txt").read_text(encoding="utf-8")


# -- AC1: the configured executor, model and escalation reach the spawn ---------------------------


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize("escalate", ["inline", "subagent", "stop"])
def test_a_floor_station_runs_on_its_alias_executor_and_escalation(shell, flags, project, child, escalate):
    write_config(project, stations(escalate=escalate, extra=ALIAS_ENV))

    lines = spawn(shell, flags, project, child, link="draft")

    environment = env_of(lines)
    assert environment["AIDIDIT_EXECUTOR"] == "floor"
    assert environment["AIDIDIT_ESCALATE"] == escalate
    assert {name: environment.get(name) for name in PIN_VARIABLES} == dict.fromkeys(PIN_VARIABLES, "pin-a")
    assert environment["LOCAL_ENDPOINT_ALIAS"] == "local-alias-a"
    assert args_of(lines)[0] == "-p"


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_floor_alias_can_name_the_binary_the_station_runs(shell, flags, project, child):
    other = fake_child(project / "other-child", project / "other-capture.txt")
    write_config(project, stations(pins=f"model_bins:\n  floor-coder: {other}\n"))

    result = run(shell, flags, project, child[0], link="draft")

    assert result.returncode == 0, result.stderr
    lines = wait_for(project / "other-capture.txt")
    assert lines[0] == f"BIN={other}"
    assert env_of(lines)["AIDIDIT_EXECUTOR"] == "floor"
    assert not child[1].exists()


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_the_dry_run_shows_the_executor_the_alias_and_the_escalation_rule(shell, flags, project, child):
    write_config(project, stations())

    result = run(shell, flags, project, child[0], flags["dry"], link="draft")

    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    shown_bin = str(child[0]).replace("\\", "\\x5c")  # the display escapes a backslash (a Windows path)
    assert lines[0].startswith(f"DRY-RUN: {shown_bin}")
    assert "DRY-RUN-ENV: AIDIDIT_EXECUTOR=floor" in lines
    assert "DRY-RUN-ENV: AIDIDIT_ESCALATE=stop" in lines
    assert "DRY-RUN-ENV: ANTHROPIC_DEFAULT_OPUS_MODEL=pin-a" in lines
    assert lines[-1] == "DRY-RUN-EXECUTOR: floor model=floor-coder escalate=stop"
    assert nothing_started(project, child)


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize("executor", ["inline", "subagent"])
def test_a_station_run_by_the_calling_session_is_named_by_the_dry_run(shell, flags, project, child, executor):
    write_config(project, stations(executor=executor, model=None, escalate=None, pins=""))

    result = run(shell, flags, project, child[0], flags["dry"], link="draft")

    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    assert lines[-1] == f"DRY-RUN-EXECUTOR: {executor}"
    assert not [line for line in lines if line.startswith("DRY-RUN-ENV")]
    assert nothing_started(project, child)


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize("executor", ["inline", "subagent"])
def test_a_station_run_by_the_calling_session_starts_nothing_exit_5(shell, flags, project, child, executor):
    write_config(project, stations(executor=executor, model=None, escalate=None, pins=""))

    result = run(shell, flags, project, child[0], link="draft")

    assert result.returncode == 5
    assert "draft" in result.stderr
    assert executor in result.stderr
    assert "nothing was started" in result.stderr
    assert nothing_started(project, child)


# -- AC2: a config that delegates what cannot be delegated is rejected at load, with the reason ------

MERGE = {"model": None, "escalate": None}
REJECTED = [
    pytest.param(
        stations("merge", **MERGE),
        ("'merge'", "floor", "cannot be delegated"),
        id="merge-to-floor",
    ),
    pytest.param(
        stations("merge", executor="subagent", **MERGE),
        ("'merge'", "subagent", "cannot be delegated"),
        id="merge-to-subagent",
    ),
    pytest.param(stations("deliver"), ("'deliver'", "network", "token", "floor"), id="deliver-on-floor"),
    pytest.param(stations("iterate"), ("'iterate'", "network", "token", "floor"), id="iterate-on-floor"),
    pytest.param(
        stations(extra="station_needs:\n  draft: token\n"),
        ("'draft'", "needs the token", "floor"),
        id="declared-token-on-floor",
    ),
    pytest.param(
        stations(extra="station_needs:\n  draft: network\n"),
        ("'draft'", "needs the network", "floor"),
        id="declared-network-on-floor",
    ),
    pytest.param(stations(executor="magic"), ("station_executors", "draft", "magic"), id="unknown-executor"),
    pytest.param(
        stations(escalate="panic"), ("station_escalation", "draft", "panic"), id="unknown-escalation"
    ),
    pytest.param(stations(model=None), ("'draft'", "station_models"), id="floor-without-an-alias"),
    pytest.param(
        stations(escalate=None), ("'draft'", "station_escalation"), id="floor-without-an-escalation"
    ),
    pytest.param(
        stations(executor=None, escalate=None),
        ("'draft'", "station_executors"),
        id="alias-without-an-executor",
    ),
    pytest.param(
        stations(executor="inline", escalate=None),
        ("'draft'", "station_models", "floor"),
        id="alias-on-inline",
    ),
    pytest.param(
        stations(executor="subagent", model=None),
        ("'draft'", "station_escalation", "floor"),
        id="escalation-on-subagent",
    ),
    pytest.param(
        stations("drfat", executor="inline", model=None, escalate=None), ("drfat",), id="unknown-station"
    ),
    pytest.param(
        stations(extra="station_needs:\n  tidy: wifi\n"), ("station_needs", "wifi"), id="unknown-need"
    ),
    pytest.param(
        "station_executors:\n  draft floor\n", ("station_executors", "unreadable"), id="line-without-a-colon"
    ),
    pytest.param(
        stations(extra="link_models:\n  draft: floor-alt\n"),
        ("'draft'", "link_models", "station_models"),
        id="two-models-for-one-station",
    ),
]


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize(("config", "needles"), REJECTED)
def test_a_config_that_cannot_be_honoured_is_rejected_at_load_and_says_why(
    shell, flags, project, child, config, needles
):
    write_config(project, config)

    result = run(shell, flags, project, child[0], flags["dry"], link="ideate")

    assert result.returncode == 2
    for needle in needles:
        assert needle in result.stderr, result.stderr
    assert "DRY-RUN" not in result.stdout
    assert nothing_started(project, child)


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_merge_handed_to_a_local_lane_stops_a_real_start_too(shell, flags, project, child):
    write_config(project, stations("merge", **MERGE))

    result = run(shell, flags, project, child[0], link="draft")

    assert result.returncode == 2
    assert "cannot be delegated" in result.stderr
    assert nothing_started(project, child)


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_an_alias_with_no_entry_in_the_model_map_stops_the_station_that_uses_it(shell, flags, project, child):
    write_config(project, stations(pins=""))

    result = run(shell, flags, project, child[0], flags["dry"], link="draft")

    assert result.returncode == 2
    assert "floor-coder" in result.stderr
    assert "'draft'" in result.stderr
    assert nothing_started(project, child)


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_an_alias_is_resolved_only_for_the_station_that_starts(shell, flags, project, child):
    write_config(project, stations("tidy", pins=""))

    result = run(shell, flags, project, child[0], flags["dry"], link="draft")

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[0].startswith("DRY-RUN:")
    assert "DRY-RUN-EXECUTOR" not in result.stdout


# -- AC3 as covered: the alias resolves through the model map at every link start --------------------


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_changing_the_pin_behind_an_alias_applies_to_the_next_start_only(shell, flags, project, child):
    write_config(project, stations(pins="model_pins:\n  floor-coder: pin-a\n"))
    first = spawn(shell, flags, project, child, link="draft")

    write_config(project, stations(pins="model_pins:\n  floor-coder: pin-b\n"))
    second = spawn(shell, flags, project, child, link="draft")

    assert env_of(first)["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "pin-a"
    assert env_of(second)["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "pin-b"
    unpinned = dict.fromkeys(PIN_VARIABLES, "")
    assert {**env_of(first), **unpinned} == {**env_of(second), **unpinned}


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_pointing_the_alias_at_another_model_applies_to_the_next_start(shell, flags, project, child):
    write_config(project, stations())
    first = spawn(shell, flags, project, child, link="draft")

    write_config(project, stations(model="floor-alt"))
    second = spawn(shell, flags, project, child, link="draft")

    assert env_of(first)["ANTHROPIC_DEFAULT_SONNET_MODEL"] == "pin-a"
    assert env_of(second)["ANTHROPIC_DEFAULT_SONNET_MODEL"] == "pin-b"


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_station_alias_marked_suspect_fails_loudly_with_its_name(shell, flags, project, child):
    write_config(project, stations(extra="models:\n  suspect: floor-coder\n"))

    result = run(shell, flags, project, child[0], link="draft")

    assert result.returncode == 4
    assert "floor-coder" in result.stderr
    assert nothing_started(project, child)


# -- the order of the keys does not matter -----------------------------------------------------------


def _sections(text: str) -> list[str]:
    blocks: list[str] = []
    for line in text.splitlines(keepends=True):
        if line.startswith(" "):
            blocks[-1] += line
        else:
            blocks.append(line)
    return blocks


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize(
    "config",
    [
        pytest.param(stations(extra=ALIAS_ENV), id="accepted"),
        pytest.param(stations("deliver"), id="rejected"),
    ],
)
def test_the_same_config_with_its_sections_in_another_order_gives_the_same_answer(
    shell, flags, project, child, config
):
    write_config(project, config)
    forward = run(shell, flags, project, child[0], flags["dry"], link="ideate")
    write_config(project, "".join(reversed(_sections(config))))

    backward = run(shell, flags, project, child[0], flags["dry"], link="ideate")

    assert (backward.returncode, backward.stdout, backward.stderr) == (
        forward.returncode,
        forward.stdout,
        forward.stderr,
    )


# -- AC4: with no station entry for the link, the spawn is today's, byte for byte -----------------------


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_link_with_no_station_entry_runs_as_the_golden_when_other_stations_are_set(
    shell, flags, project, child
):
    write_config(project, stations("tidy") + "station_executors:\n  investigate: inline\n")

    lines = spawn(shell, flags, project, child, link="draft")

    assert normalised(lines, project) == golden_of(shell)
    assert not set(ENV_VARIABLES) & set(env_of(lines))


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_config_with_empty_station_sections_runs_as_the_golden(shell, flags, project, child):
    write_config(project, "station_executors:\nstation_models:\nstation_escalation:\nstation_needs:\n")

    lines = spawn(shell, flags, project, child, link="draft")

    assert normalised(lines, project) == golden_of(shell)
