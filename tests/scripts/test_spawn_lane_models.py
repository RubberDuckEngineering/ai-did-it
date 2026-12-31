"""Per-link model routing and pinning: the same rows run against both lane spawn scripts.

The config (`.specify/extensions/aididit/aididit-config.yml`, read from the project root) may assign a
model to a lane link. With no such map the scripts behave exactly as before: the global
`AIDIDIT_CLAUDE_BIN`, and nothing extra in the child's environment (a golden captured before the
feature pins the command line and the environment). Every row uses a fake child process and
placeholder model names; nothing here touches a network.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.scripts.test_spawn_lane import BASH, SHELLS, _args, _bash

GOLDEN_DIR = Path(__file__).parent / "golden"
CONFIG_PATH = Path(".specify") / "extensions" / "aididit" / "aididit-config.yml"
PIN_VARIABLES = (
    "ANTHROPIC_DEFAULT_OPUS_MODEL",
    "ANTHROPIC_DEFAULT_SONNET_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL",
)
VOLATILE = ("PWD", "OLDPWD", "SHLVL", "_", "PSModulePath")
# On macOS, CoreFoundation sets this in any process that loads it (PowerShell does), as
# 0x<user id>:0x0:0x0, so the PowerShell script's child inherits it with no help from the scripts. Only that
# name in that shape is left out of the capture: any other variable, or a different value, still shows.
PLATFORM_MARKER = "__CF_USER_TEXT_ENCODING"
PLATFORM_MARKER_SHAPE = re.compile(r"0x[0-9A-F]+:0x[0-9A-F]+:0x[0-9A-F]+")
SPAWN_ONLY = pytest.mark.skipif(BASH is None or sys.platform == "win32", reason="POSIX detached spawn")


def fake_child(path: Path, capture: Path) -> Path:
    """A child that records its argv and its environment (sorted) to `capture`, then exits."""
    path.write_text(
        "#!/usr/bin/env bash\n"
        f'out="{capture.as_posix()}"\n'
        '{ printf "BIN=%s\\n" "$0"; for a in "$@"; do printf "ARG=%s\\n" "$a"; done; '
        'env | LC_ALL=C sort; } > "$out.tmp"\n'
        'mv "$out.tmp" "$out"\n'
        # Linger briefly, as a real agent does: a child that exits at once can make PowerShell's
        # Start-Process fail with a broken pipe while it wires up the redirected streams.
        "sleep 1\n",
        encoding="utf-8",
    )
    path.chmod(0o755)
    return path


def write_config(project: Path, text: str) -> None:
    target = project / CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "prompt.md").write_text("Handoff: carry on.", encoding="utf-8")
    return tmp_path


@pytest.fixture
def child(project: Path) -> tuple[Path, Path]:
    capture = project / "child-capture.txt"
    return fake_child(project / "fake-child", capture), capture


def run(
    shell, flags, project: Path, bin_path: Path | None, *extra: str, link="draft", lane="lane-a", env=None
):
    environment = {
        "PATH": os.environ["PATH"],
        "HOME": str(project / "dir-a"),
        "LANG": "C.UTF-8",
        **(env or {}),
    }
    if bin_path is not None:
        environment["AIDIDIT_CLAUDE_BIN"] = str(bin_path)
    return subprocess.run(
        shell(*_args(flags, lane, link, "prompt.md"), *extra),
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
        timeout=60,
        check=False,
    )


def wait_for(capture: Path) -> list[str]:
    deadline = time.monotonic() + 15
    while not capture.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert capture.exists(), "the fake child never ran"
    return capture.read_text(encoding="utf-8").splitlines()


def spawn(shell, flags, project: Path, child: tuple[Path, Path], *, bin_path="child", link="draft", env=None):
    fake, capture = child
    if capture.exists():
        capture.unlink()
    result = run(shell, flags, project, fake if bin_path == "child" else bin_path, link=link, env=env)
    assert result.returncode == 0, result.stderr
    return wait_for(capture)


def env_of(lines: list[str]) -> dict[str, str]:
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith(("BIN=", "ARG=")))


def args_of(lines: list[str]) -> list[str]:
    return [line[4:] for line in lines if line.startswith("ARG=")]


def normalised(lines: list[str], project: Path) -> str:
    """The child's argv and environment with what varies per run (paths, shell bookkeeping) replaced."""
    out = []
    for line in lines:
        name, _, value = line.partition("=")
        if (
            name in VOLATILE
            or name == "PATH"
            or (name == PLATFORM_MARKER and PLATFORM_MARKER_SHAPE.fullmatch(value))
        ):
            continue
        out.append(line.replace(str(project), "<project>"))
    return "\n".join(out) + "\n"


MODELS = """\
models:
  default: model-a, model-b
  suspect: model-b
link_models:
  draft: model-a
  deliver: model-b
model_pins:
  model-a: pin-a
model_bins:
  model-b: {bin}
model_env:
  model-b.LOCAL_ENDPOINT_ALIAS: local-alias-a
"""


# -- the no-map golden: today's behaviour, byte for byte --------------------------------------


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize("with_config", [False, True], ids=["no-config", "config-without-a-map"])
def test_without_a_map_the_command_line_and_environment_are_the_golden(
    shell, flags, project, child, with_config
):
    if with_config:
        write_config(project, "board:\n  provider: markdown\nlanes:\n  runner: claude\n  max_parallel: 3\n")
    id_ = "bash" if shell is _bash else "pwsh"

    lines = spawn(shell, flags, project, child)

    golden = (GOLDEN_DIR / f"spawn-lane-{id_}.txt").read_text(encoding="utf-8")
    assert normalised(lines, project) == golden
    assert not set(PIN_VARIABLES) & set(env_of(lines))


# A macOS process carries variables the platform adds, not the scripts: CoreFoundation sets
# `__CF_USER_TEXT_ENCODING` (0x<user id>:0x0:0x0) in any process that loads it, PowerShell included,
# and a terminal adds `TERM_PROGRAM`. The scripts inherit the environment as they always did.
MACOS_LIKE = {"__CF_USER_TEXT_ENCODING": "0x1F5:0x0:0x0", "TERM_PROGRAM": "term-a"}


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_an_environment_with_macos_variables_still_matches_the_golden(shell, flags, project, child):
    id_ = "bash" if shell is _bash else "pwsh"

    lines = spawn(shell, flags, project, child, env=MACOS_LIKE)

    golden = (GOLDEN_DIR / f"spawn-lane-{id_}.txt").read_text(encoding="utf-8")
    # No allowlist was added: an inherited variable reaches the child, and is the one extra line.
    assert env_of(lines)["TERM_PROGRAM"] == "term-a"
    assert normalised(lines, project) == golden.replace(
        "LANG=C.UTF-8\n", "LANG=C.UTF-8\nTERM_PROGRAM=term-a\n"
    )


def test_only_the_platform_marker_in_its_own_shape_is_left_out_of_the_capture(project):
    kept = [
        "__CF_USER_TEXT_ENCODING=leaked",
        "__CF_USER_TEXT_ENCODING=",
        "__CF_OTHER=0x1F5:0x0:0x0",
        "TERM_PROGRAM=term-a",
    ]

    assert normalised(["__CF_USER_TEXT_ENCODING=0x1F5:0x0:0x0", *kept], project) == "\n".join(kept) + "\n"


# -- AC1: an assigned model reaches the child, at its pin ------------------------------------


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_an_assigned_claude_model_runs_at_its_pin(shell, flags, project, child):
    write_config(project, MODELS.format(bin=child[0]))

    lines = spawn(shell, flags, project, child, link="draft")

    environment = env_of(lines)
    assert {name: environment.get(name) for name in PIN_VARIABLES} == dict.fromkeys(PIN_VARIABLES, "pin-a")
    assert args_of(lines)[0] == "-p"


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_an_assigned_local_model_uses_its_own_binary_and_environment(shell, flags, project, child):
    other = fake_child(project / "other-child", project / "other-capture.txt")
    write_config(project, MODELS.format(bin=other).replace("suspect: model-b", "suspect: model-z"))

    result = run(shell, flags, project, child[0], link="deliver")

    assert result.returncode == 0, result.stderr
    lines = wait_for(project / "other-capture.txt")
    assert lines[0] == f"BIN={other}"
    assert env_of(lines)["LOCAL_ENDPOINT_ALIAS"] == "local-alias-a"
    assert not set(PIN_VARIABLES) & set(env_of(lines))
    assert not child[1].exists()


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_the_dry_run_shows_the_routed_binary_and_the_pin(shell, flags, project, child):
    write_config(project, MODELS.format(bin=child[0]).replace("suspect: model-b", "suspect: model-z"))

    local = run(shell, flags, project, None, flags["dry"], link="deliver")
    pinned = run(shell, flags, project, child[0], flags["dry"], link="draft")

    assert local.returncode == 0, local.stderr
    shown_bin = str(child[0]).replace("\\", "\\x5c")  # the display escapes a backslash (a Windows path)
    assert local.stdout.splitlines()[0].startswith(f"DRY-RUN: {shown_bin}")
    assert pinned.returncode == 0, pinned.stderr
    assert "ANTHROPIC_DEFAULT_OPUS_MODEL=pin-a" in pinned.stdout


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_link_with_no_entry_runs_as_it_does_today(shell, flags, project, child):
    write_config(project, "link_models:\n  deliver: model-a\nmodel_pins:\n  model-a: pin-a\n")

    lines = spawn(shell, flags, project, child, link="ideate")

    assert not set(PIN_VARIABLES) & set(env_of(lines))
    assert lines[0] == f"BIN={child[0]}"


# -- AC2: a newer version is not picked up until the config approves it ----------------------


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_newer_version_listed_in_the_config_is_not_used_until_it_is_the_pin(shell, flags, project, child):
    write_config(
        project,
        "models:\n  default: model-a\nmodel_pins:\n  model-a: pin-a\n  model-a-next: pin-newer\n",
    )

    lines = spawn(shell, flags, project, child, link="iterate")

    assert env_of(lines)["ANTHROPIC_DEFAULT_SONNET_MODEL"] == "pin-a"
    assert "pin-newer" not in "\n".join(lines)


# -- AC3: an edit applies at the next link start, with no stage file touched ------------------


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_changed_assignment_applies_to_the_next_link(shell, flags, project, child):
    write_config(project, "link_models:\n  draft: model-a\nmodel_pins:\n  model-a: pin-a\n  model-b: pin-b\n")
    first = spawn(shell, flags, project, child, link="draft")

    write_config(project, "link_models:\n  draft: model-b\nmodel_pins:\n  model-a: pin-a\n  model-b: pin-b\n")
    second = spawn(shell, flags, project, child, link="draft")

    assert env_of(first)["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "pin-a"
    assert env_of(second)["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "pin-b"


# -- AC4: a suspect model is excluded from defaults and fails loudly when named ---------------


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_suspect_model_is_skipped_when_the_default_is_chosen(shell, flags, project, child):
    write_config(
        project,
        "models:\n  default: model-b, model-a\n  suspect: model-b\n"
        "model_pins:\n  model-a: pin-a\n  model-b: pin-b\n",
    )

    lines = spawn(shell, flags, project, child, link="tidy")

    assert env_of(lines)["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "pin-a"


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_an_explicit_assignment_to_a_suspect_model_fails_loudly_and_starts_nothing(
    shell, flags, project, child
):
    write_config(
        project,
        "models:\n  suspect: model-b\nlink_models:\n  draft: model-b\nmodel_pins:\n  model-b: pin-b\n",
    )

    result = run(shell, flags, project, child[0], link="draft")

    assert result.returncode == 4
    assert "model-b" in result.stderr
    assert "suspect" in result.stderr
    assert not (project / ".specify" / "aididit").exists()
    assert not child[1].exists()


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_clearing_the_suspect_flag_lets_the_assignment_work(shell, flags, project, child):
    write_config(
        project,
        "models:\n  suspect: model-b\nlink_models:\n  draft: model-b\nmodel_pins:\n  model-b: pin-b\n",
    )
    assert run(shell, flags, project, child[0], link="draft").returncode == 4

    write_config(
        project, "models:\n  suspect: \nlink_models:\n  draft: model-b\nmodel_pins:\n  model-b: pin-b\n"
    )
    lines = spawn(shell, flags, project, child, link="draft")

    assert env_of(lines)["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "pin-b"


# -- a malformed map is an error, never a silent fallback ------------------------------------


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize(
    ("config", "needle"),
    [
        ("link_models:\n  draft model-a\nmodel_pins:\n  model-a: pin-a\n", "link_models"),
        ("link_models:\n  draftt: model-a\nmodel_pins:\n  model-a: pin-a\n", "draftt"),
        ("link_models:\n  draft: model-x\nmodel_pins:\n  model-a: pin-a\n", "model-x"),
        ("link_models:\n  draft: model-a\nmodel_env:\n  model-a: oops\n", "model_env"),
    ],
    ids=["no-colon", "unknown-link", "unknown-model", "env-without-a-name"],
)
def test_a_malformed_map_exits_2_and_says_what_is_wrong(shell, flags, project, child, config, needle):
    write_config(project, config)

    result = run(shell, flags, project, child[0], flags["dry"], link="draft")

    assert result.returncode == 2
    assert needle in result.stderr
    assert not child[1].exists()
