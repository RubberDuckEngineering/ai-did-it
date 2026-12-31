"""A floor station's child gets an environment built from an allowlist, not inherited.

The same rows run against both lane spawn scripts. A `floor` station (`station_executors.<station>: floor`)
runs on a local model. Its child receives only the OS basics the docs justify one by one, the `AIDIDIT_*`
variables, and what the config gives its alias (the model's pins and `model_env`); every other variable of
the calling environment is dropped, so the parent's credentials never reach it. The dry run lists the
dropped names, never a value. A `model_env` entry of a floor alias that names a credential is refused when
the config loads. Links that are not floor stations inherit as before (the goldens of
`test_spawn_lane_models` pin that). Every row uses a fake child and distinct marker values; nothing here
touches a network.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from aididit._pack import PACK_DIR
from tests.scripts.test_spawn_lane import BASH_SCRIPT, PWSH, PWSH_SCRIPT, SHELLS, _args, _bash
from tests.scripts.test_spawn_lane_models import (
    PIN_VARIABLES,
    SPAWN_ONLY,
    VOLATILE,
    env_of,
    fake_child,
    wait_for,
    write_config,
)
from tests.scripts.test_spawn_lane_stations import ALIAS_ENV, stations

MARKER = "leakprobeqzx"
AUTH_VALUE = "auth-value-a"
CONFIG = ".specify/extensions/aididit/aididit-config.yml"
CREDENTIALS = {
    "GH_TOKEN": MARKER,
    "GITHUB_TOKEN": MARKER,
    "X_API_KEY": MARKER,
    "SSH_AUTH_SOCK": MARKER,
    "MY_THING": MARKER,
}
SUFFIX_RULE = "it ends in _TOKEN, _KEY, _SECRET or _PASSWORD"
NAMED_RULE = "it is TOKEN, KEY, SECRET, PASSWORD, SSH_AUTH_SOCK or GIT_ASKPASS"
NEVER_EXEMPT = "GH_TOKEN, GITHUB_TOKEN, SSH_AUTH_SOCK, GIT_ASKPASS, ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN"
# The words the docs justify, the prefixes, and what the dry run never lists.
ALLOWED = [
    "PATH",
    "HOME",
    "USERPROFILE",
    "TEMP",
    "TMP",
    "TMPDIR",
    "LANG",
    "TZ",
    "SystemRoot",
    "ComSpec",
    "PATHEXT",
    "windir",
]
PREFIXES = ["LC_", "AIDIDIT_"]
UNREPORTED = ["_", "PWD", "OLDPWD", "SHLVL", "PSModulePath"]
CREDENTIAL_NAME = re.compile(
    r"(_TOKEN|_KEY|_SECRET|_PASSWORD)\Z|\A(TOKEN|KEY|SECRET|PASSWORD|SSH_AUTH_SOCK|GIT_ASKPASS)\Z"
)


# Names a platform's own runtime or shell puts into a process's environment, which neither the caller nor the
# scripts chose. The floor drops them like every other name outside the allowlist, so the dry run lists them,
# and a runner of that platform sees them in "DRY-RUN-DROPPED". The expected-value rows below leave out ONLY
# these exact names. The list was read from the CI runs, one name at a time, and is not a pattern: a name that
# is not here (`__CF_OTHER`, `ProgramFilesX`) still shows, and so does every planted credential. The allowlist
# in the scripts is not touched by this list.
PLATFORM_NAMES = (
    "__CF_USER_TEXT_ENCODING",  # macOS: CoreFoundation sets it in a PowerShell process, 0x<user id>:0x0:0x0
    "EXEPATH",  # Windows, Git for Windows' bash: its start-up profile sets it
    "MSYSTEM",  # Windows, Git for Windows' bash: the name of the MSYS subsystem, set by its profile
    "PLINK_PROTOCOL",  # Windows, Git for Windows' bash: set by its profile
    "TERM",  # Windows, Git for Windows' bash: set by its profile
)
DROPPED_PREFIX = "DRY-RUN-DROPPED: "


def dropped_names(stdout: str, platform: tuple[str, ...] = PLATFORM_NAMES) -> list[str]:
    """The names the dry run says it dropped, in its own order, without the platform names; [] for (none)."""
    line = next(line for line in stdout.splitlines() if line.startswith(DROPPED_PREFIX))
    text = line.removeprefix(DROPPED_PREFIX)
    names = [] if text == "(none)" else text.split(",")
    return [name for name in names if name not in platform]


def child_name(shell) -> str:
    return "bash" if shell is _bash else "pwsh"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "prompt.md").write_text("Handoff: carry on.", encoding="utf-8")
    return tmp_path


@pytest.fixture
def child(project: Path) -> tuple[Path, Path]:
    capture = project / "child-capture.txt"
    return fake_child(project / "fake-child", capture), capture


def parent(project: Path, bin_path: Path, **more: str) -> dict[str, str]:
    """The calling environment: the allowed basics, credentials and look-alikes carrying MARKER."""
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(project / "dir-a"),
        "LANG": "C.UTF-8",
        "TZ": "UTC",
        "LC_ALL": "C.UTF-8",
        "LC_CTYPE": "C.UTF-8",
        "AIDIDIT_X": "x-value",
        "AIDIDIT_CLAUDE_BIN": str(bin_path),
        **CREDENTIALS,
        "LCX_THING": MARKER,
        "AIDIDITX": MARKER,
        **more,
    }


def launch(shell, flags, project: Path, environment: dict[str, str], *extra: str, link="draft"):
    return subprocess.run(
        shell(*_args(flags, "lane-a", link, "prompt.md"), *extra),
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
        timeout=60,
        check=False,
    )


def floor_child_env(shell, flags, project, child, environment) -> dict[str, str]:
    capture = child[1]
    if capture.exists():
        capture.unlink()
    result = launch(shell, flags, project, environment)
    assert result.returncode == 0, result.stderr
    return env_of(wait_for(capture))


def names_of(environment: dict[str, str]) -> set[str]:
    return {name for name in environment if name not in VOLATILE}


FLOOR = stations(extra=ALIAS_ENV)
EXPECTED_NAMES = {
    "PATH",
    "HOME",
    "LANG",
    "TZ",
    "LC_ALL",
    "LC_CTYPE",
    "AIDIDIT_X",
    "AIDIDIT_CLAUDE_BIN",
    "AIDIDIT_EXECUTOR",
    "AIDIDIT_ESCALATE",
    "LOCAL_ENDPOINT_ALIAS",
    *PIN_VARIABLES,
}


# -- the child holds only what the allowlist, the map and AIDIDIT_* give it ------------------------


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_floor_child_gets_the_allowlist_the_map_and_aididit_and_nothing_else(shell, flags, project, child):
    write_config(project, FLOOR)

    environment = floor_child_env(shell, flags, project, child, parent(project, child[0]))

    assert names_of(environment) == EXPECTED_NAMES


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_no_marker_value_reaches_a_floor_child(shell, flags, project, child):
    write_config(project, FLOOR)
    child[1].unlink(missing_ok=True)

    launch(shell, flags, project, parent(project, child[0]))
    text = "\n".join(wait_for(child[1]))

    assert MARKER not in text


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_an_allowed_name_keeps_the_value_the_caller_gave_it(shell, flags, project, child):
    write_config(project, FLOOR)

    environment = floor_child_env(shell, flags, project, child, parent(project, child[0]))

    assert environment["HOME"] == str(project / "dir-a")
    assert (environment["LANG"], environment["TZ"], environment["AIDIDIT_X"]) == ("C.UTF-8", "UTC", "x-value")
    # PowerShell puts its own folder in front of PATH when it starts, whatever the caller gave it.
    assert environment["PATH"].endswith(os.environ["PATH"])


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_value_the_map_gives_replaces_the_callers(shell, flags, project, child):
    write_config(project, FLOOR)
    environment = parent(
        project, child[0], AIDIDIT_EXECUTOR="inline", ANTHROPIC_DEFAULT_OPUS_MODEL="caller-pin"
    )

    seen = floor_child_env(shell, flags, project, child, environment)

    assert seen["AIDIDIT_EXECUTOR"] == "floor"
    assert seen["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "pin-a"


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_prefixes_match_by_the_underscore_so_look_alikes_are_dropped(shell, flags, project, child):
    write_config(project, FLOOR)

    environment = floor_child_env(shell, flags, project, child, parent(project, child[0]))

    assert {"LC_ALL", "LC_CTYPE", "AIDIDIT_X"} <= set(environment)
    assert not {"LCX_THING", "AIDIDITX"} & set(environment)


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_names_are_compared_the_way_each_shell_compares_them(shell, flags, project, child):
    write_config(project, FLOOR)
    environment = parent(project, child[0], lc_time=MARKER, Lang=MARKER)

    seen = floor_child_env(shell, flags, project, child, environment)

    # bash compares names exactly, as its variables are case-sensitive; PowerShell folds case.
    folded = {"lc_time", "Lang"} & set(seen)
    assert folded == ({"lc_time", "Lang"} if child_name(shell) == "pwsh" else set())


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_name_that_is_not_a_plain_identifier_is_dropped_and_never_listed(shell, flags, project, child):
    write_config(project, FLOOR)
    odd = {"ODD.NAME": MARKER, "A-B": MARKER, "AIDIDIT_" + chr(0x0661): MARKER}

    seen = floor_child_env(shell, flags, project, child, parent(project, child[0], **odd))
    dry = launch(shell, flags, project, parent(project, child[0], **odd), flags["dry"])

    assert not set(odd) & set(seen)
    assert MARKER not in dry.stdout + dry.stderr
    assert "ODD" not in dry.stdout


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_floor_child_still_starts_when_only_path_is_set(shell, flags, project, child):
    write_config(project, stations())
    bare = {"PATH": os.environ["PATH"], "AIDIDIT_CLAUDE_BIN": str(child[0])}
    if child_name(shell) == "pwsh":
        bare["HOME"] = str(project / "dir-a")  # PowerShell itself needs a home folder to start

    seen = floor_child_env(shell, flags, project, child, bare)

    assert names_of(seen) == {
        "PATH",
        "AIDIDIT_CLAUDE_BIN",
        "AIDIDIT_EXECUTOR",
        "AIDIDIT_ESCALATE",
        *PIN_VARIABLES,
        *bare.keys() - {"PATH", "AIDIDIT_CLAUDE_BIN"},
    }


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_very_large_environment_is_dropped_without_trouble(shell, flags, project, child):
    write_config(project, FLOOR)
    bulk = {f"BULK_{index:04d}": MARKER + "x" * 200 for index in range(800)}

    seen = floor_child_env(shell, flags, project, child, parent(project, child[0], **bulk))

    assert names_of(seen) == EXPECTED_NAMES


# -- the dry run names what is dropped, never a value ----------------------------------------------


def _dry(shell, flags, project, child, environment, link="draft"):
    result = launch(shell, flags, project, environment, flags["dry"], link=link)
    assert result.returncode == 0, result.stderr
    return result


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_the_dry_run_lists_the_dropped_names_sorted_and_no_value(shell, flags, project, child):
    write_config(project, FLOOR)

    result = _dry(shell, flags, project, child, parent(project, child[0]))

    lines = result.stdout.splitlines()
    assert dropped_names(result.stdout) == [
        "AIDIDITX",
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "LCX_THING",
        "MY_THING",
        "SSH_AUTH_SOCK",
        "X_API_KEY",
    ]
    assert lines[-1].startswith("DRY-RUN-EXECUTOR: floor")
    assert lines.index(next(line for line in lines if line.startswith("DRY-RUN-DROPPED"))) == len(lines) - 2
    assert MARKER not in result.stdout + result.stderr


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_the_dry_run_says_none_when_nothing_is_dropped(shell, flags, project, child):
    write_config(project, FLOOR)
    environment = {"PATH": os.environ["PATH"], "HOME": "h", "AIDIDIT_CLAUDE_BIN": str(child[0])}

    result = _dry(shell, flags, project, child, environment)

    assert dropped_names(result.stdout) == []


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_the_shells_own_bookkeeping_names_are_dropped_but_never_listed(shell, flags, project, child):
    write_config(project, FLOOR)
    bookkeeping = dict.fromkeys(UNREPORTED, MARKER)
    environment = {
        "PATH": os.environ["PATH"],
        "HOME": "h",
        "AIDIDIT_CLAUDE_BIN": str(child[0]),
        **bookkeeping,
    }

    result = _dry(shell, flags, project, child, environment)

    assert dropped_names(result.stdout) == []
    assert MARKER not in result.stdout + result.stderr


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_link_that_is_not_a_floor_station_has_no_dropped_line(shell, flags, project, child):
    write_config(project, FLOOR)

    result = _dry(shell, flags, project, child, parent(project, child[0]), link="ideate")

    assert "DRY-RUN-DROPPED" not in result.stdout


# -- a platform's own names: left out of the expected value by name, and nothing else ---------------
#
# The rows start the scripts with names a macOS or a Windows process carries injected into the
# environment, so they run the same on any OS and do not depend on what a runner adds by itself.

PLANTED = ["AIDIDITX", "GH_TOKEN", "GITHUB_TOKEN", "LCX_THING", "MY_THING", "SSH_AUTH_SOCK", "X_API_KEY"]
# What the rows inject, spelled out here and not read from PLATFORM_NAMES, so that emptying, widening or
# adding to that list changes what the rows see: the macOS name and the Git for Windows bash names.
INJECTED = ["__CF_USER_TEXT_ENCODING", "EXEPATH", "MSYSTEM", "PLINK_PROTOCOL", "TERM"]
# Names a Windows process carries that are NOT on the fixed list: they must keep showing as dropped. ONE
# spelling per name: a Windows environment block ignores case, so two spellings of one name (ProgramFiles
# and PROGRAMFILES) collapse into a single name before either script sees them. A case variant of a name on
# the fixed list is covered by the helper's unit row, which runs on every OS.
WINDOWS_LIKE = ["PROGRAMFILES", "appdata", "COMPUTERNAME", "OS", "PROCESSOR_ARCHITECTURE"]
NOT_ON_THE_LIST = ["__CF_OTHER", "ProgramFilesX", *WINDOWS_LIKE]
# Names that differ in more than case, in both orders of upper case, underscore and lower case.
MIXED = ["Zed", "alpha", "_B", "a_b", "path2", "ProgramFilesX", "__CF_OTHER", "B2", "b1"]
# Names the allowlist spells in one exact case; their lower-case spellings are other names on a POSIX
# system, and bash keeps that exact-case rule for them. On a Windows environment block a lower-case
# spelling of a name the environment already holds is the same name, so each row injects only
# spellings that have no upper-case twin in its environment. Git for Windows' bash sets TEMP and TMP
# itself (SHELL_OWN_NAMES): `temp` and `tmp` would collapse into them there, so they are tested in a
# POSIX-only row, next to the real ones.
LOWER_CASE_OF_ALLOWED = ["home", "lang", "tz", "tmpdir", "userprofile", "pathext"]
LOWER_CASE_NEXT_TO_ITS_OWN = ["temp", "tmp"]
SHELL_OWN_NAMES = ["TEMP", "TMP"]
LOWER_CASE_ROW = "the lower-case spellings of the allowed names"


def _names(extra: list[str]) -> dict[str, str]:
    return dict.fromkeys(extra, MARKER)


def windows_block(environment: dict[str, str]) -> dict[str, str]:
    """The environment as a Windows process holds it: names compare without regard to case, so two
    spellings of one name are one entry, and the last one given is the spelling that stays. The rows pass
    their environment through this on every OS, so a name that only exists as a case twin of another fails
    here the way it does on a Windows runner."""
    kept = {name.lower(): name for name in environment}
    return {name: environment[name] for name in kept.values()}


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_the_platform_names_are_listed_by_the_dry_run_and_left_out_by_name_only(shell, flags, project, child):
    write_config(project, FLOOR)
    environment = windows_block(parent(project, child[0], **_names(INJECTED)))

    result = _dry(shell, flags, project, child, environment)

    assert dropped_names(result.stdout, platform=()) == sorted([*PLANTED, *INJECTED])
    assert dropped_names(result.stdout) == PLANTED
    assert MARKER not in result.stdout + result.stderr


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_name_that_is_not_on_the_fixed_list_still_shows_as_dropped(shell, flags, project, child):
    write_config(project, FLOOR)
    environment = windows_block(parent(project, child[0], **_names([*INJECTED, *NOT_ON_THE_LIST])))

    result = _dry(shell, flags, project, child, environment)

    assert dropped_names(result.stdout) == sorted([*PLANTED, *NOT_ON_THE_LIST])


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_both_shells_list_the_dropped_names_in_the_same_byte_order(shell, flags, project, child):
    write_config(project, FLOOR)
    environment = windows_block(parent(project, child[0], **_names(MIXED)))

    result = _dry(shell, flags, project, child, environment)

    # Upper case before `_` before lower case, as a byte sort gives; PowerShell sorts ordinally too.
    assert dropped_names(result.stdout) == sorted([*PLANTED, *MIXED])
    assert sorted(MIXED) == ["B2", "ProgramFilesX", "Zed", "_B", "__CF_OTHER", "a_b", "alpha", "b1", "path2"]


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_no_platform_name_reaches_a_floor_child_and_the_allowlist_is_as_it_was(shell, flags, project, child):
    write_config(project, FLOOR)
    injected = _names([*INJECTED, *NOT_ON_THE_LIST])

    seen = floor_child_env(shell, flags, project, child, windows_block(parent(project, child[0], **injected)))

    assert names_of(seen) == EXPECTED_NAMES


# What each row above injects on top of the calling environment's own names, from the constants the rows use.
INJECTIONS = {
    "the platform names": INJECTED,
    "the names that are not on the list": [*INJECTED, *NOT_ON_THE_LIST],
    "the byte-order names": MIXED,
    LOWER_CASE_ROW: LOWER_CASE_OF_ALLOWED,
}


def _row_base_names(row: str) -> list[str]:
    """The names a row's environment holds before its injection: the calling environment's own (minus
    the allowed basics the lower-case row replaces) and the names Git for Windows' bash adds."""
    environment = parent(Path("project"), Path("child"))
    if row == LOWER_CASE_ROW:
        environment = _without_allowed_basics(environment)
    return [*environment, *SHELL_OWN_NAMES]


@pytest.mark.parametrize("row", INJECTIONS)
def test_no_two_names_injected_together_are_the_same_name_when_case_is_ignored(row):
    names = [*_row_base_names(row), *INJECTIONS[row]]
    folded = [name.lower() for name in names]

    twins = sorted({name for name in names if folded.count(name.lower()) > 1})

    assert twins == [], "a Windows environment block would hold each of these once, whatever the spelling"


def test_a_windows_block_keeps_one_spelling_of_a_name_and_the_last_one_given():
    environment = {"ProgramFiles": "a", "PATH": "p", "PROGRAMFILES": "b", "Path2": "q"}

    assert windows_block(environment) == {"PATH": "p", "PROGRAMFILES": "b", "Path2": "q"}


def test_only_the_exact_platform_names_are_taken_out_of_a_dropped_line():
    kept = ["TERM_X", "term", "Term", "__CF_USER_TEXT_ENCODINGX", "EXEPATH2", "GH_TOKEN", "MSYSTEM_X"]
    line = DROPPED_PREFIX + ",".join(sorted([*kept, *INJECTED]))

    assert dropped_names(line) == sorted(kept)
    assert dropped_names(DROPPED_PREFIX + "(none)") == []
    assert dropped_names(DROPPED_PREFIX + ",".join(INJECTED)) == []


def test_the_fixed_list_holds_no_credential_name_and_no_allowed_name():
    assert len(set(PLATFORM_NAMES)) == len(PLATFORM_NAMES)
    for name in PLATFORM_NAMES:
        assert re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
        assert not CREDENTIAL_NAME.search(name), name
        assert name not in ALLOWED and not name.startswith(tuple(PREFIXES)), name


# -- the three Windows names, in the case a shell presents them -------------------------------------
#
# Git for Windows' bash shows SystemRoot, ComSpec and windir in upper case (SYSTEMROOT, COMSPEC, WINDIR) and
# a Windows process cannot start without SystemRoot. The bash floor matches those three names, and only
# those, without regard to case and hands the child each under the spelling it arrived in; PowerShell folds
# case for the whole allowlist already. Every other name stays an exact match in bash. Each environment below
# holds ONE spelling of a name, as a Windows environment block does.

WINDOWS_SPELLINGS = [
    "SYSTEMROOT",
    "systemroot",
    "SystemRoot",
    "COMSPEC",
    "comspec",
    "ComSpec",
    "WINDIR",
    "WinDir",
    "windir",
]
LOOK_ALIKES = ["SYSTEMROOTX", "XSYSTEMROOT", "COMSPECS", "WINDIRS", "SystemRoot2", "Comspec_"]
BASH_ONLY = [shell for shell in SHELLS if shell.id == "bash"]
CASE_SENSITIVE_ONLY = pytest.mark.skipif(
    sys.platform == "win32", reason="a Windows environment block ignores case: it cannot hold PATH and path"
)


@SPAWN_ONLY
@pytest.mark.parametrize("spelling", WINDOWS_SPELLINGS)
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_windows_name_reaches_a_floor_child_in_the_case_it_arrived_in(
    shell, flags, project, child, spelling
):
    write_config(project, FLOOR)
    environment = windows_block(parent(project, child[0], **{spelling: "windows-value"}))

    seen = floor_child_env(shell, flags, project, child, environment)

    assert seen[spelling] == "windows-value"
    assert names_of(seen) == EXPECTED_NAMES | {spelling}


@pytest.mark.parametrize("spelling", WINDOWS_SPELLINGS)
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_kept_windows_name_is_not_listed_as_dropped(shell, flags, project, child, spelling):
    write_config(project, FLOOR)
    environment = windows_block(parent(project, child[0], **{spelling: MARKER}))

    result = _dry(shell, flags, project, child, environment)

    assert dropped_names(result.stdout) == PLANTED


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_name_that_only_looks_like_a_windows_name_is_dropped_and_listed(shell, flags, project, child):
    write_config(project, FLOOR)
    environment = windows_block(parent(project, child[0], **_names(LOOK_ALIKES)))

    result = _dry(shell, flags, project, child, environment)

    assert dropped_names(result.stdout) == sorted([*PLANTED, *LOOK_ALIKES])
    assert MARKER not in result.stdout + result.stderr


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_look_alike_of_a_windows_name_never_reaches_a_floor_child(shell, flags, project, child):
    write_config(project, FLOOR)
    environment = windows_block(parent(project, child[0], **_names(LOOK_ALIKES)))

    seen = floor_child_env(shell, flags, project, child, environment)

    assert names_of(seen) == EXPECTED_NAMES


def _without_allowed_basics(environment: dict[str, str]) -> dict[str, str]:
    return {name: value for name, value in environment.items() if name.lower() not in LOWER_CASE_OF_ALLOWED}


@pytest.mark.parametrize(("shell", "flags"), BASH_ONLY)
def test_bash_still_drops_the_lower_case_spelling_of_every_other_allowed_name(shell, flags, project, child):
    write_config(project, FLOOR)
    environment = _without_allowed_basics(parent(project, child[0])) | _names(LOWER_CASE_OF_ALLOWED)
    # Git for Windows' bash adds TEMP and TMP to its own environment: the row carries them too, and passes the
    # whole through the Windows block, so it holds on a Windows runner as it does here.
    environment = windows_block(environment | _names(SHELL_OWN_NAMES))

    result = _dry(shell, flags, project, child, environment)

    assert dropped_names(result.stdout) == sorted([*PLANTED, *LOWER_CASE_OF_ALLOWED])


@CASE_SENSITIVE_ONLY
@pytest.mark.parametrize(("shell", "flags"), BASH_ONLY)
def test_bash_still_drops_a_lower_case_temp_and_tmp_next_to_the_real_ones(shell, flags, project, child):
    write_config(project, FLOOR)
    environment = parent(project, child[0], **_names([*SHELL_OWN_NAMES, *LOWER_CASE_NEXT_TO_ITS_OWN]))

    result = _dry(shell, flags, project, child, environment)

    assert dropped_names(result.stdout) == sorted([*PLANTED, *LOWER_CASE_NEXT_TO_ITS_OWN])


@CASE_SENSITIVE_ONLY
@pytest.mark.parametrize(("shell", "flags"), BASH_ONLY)
def test_bash_still_drops_a_lower_case_path_next_to_the_real_one(shell, flags, project, child):
    write_config(project, FLOOR)
    environment = parent(project, child[0], path=MARKER, Path=MARKER)

    result = _dry(shell, flags, project, child, environment)

    assert dropped_names(result.stdout) == sorted([*PLANTED, "Path", "path"])


def test_no_environment_of_the_windows_name_rows_holds_two_spellings_of_one_name():
    base = list(parent(Path("project"), Path("child")))
    for names in ([*base, *LOOK_ALIKES], *([*base, spelling] for spelling in WINDOWS_SPELLINGS)):
        folded = [name.lower() for name in names]
        assert sorted({name for name in names if folded.count(name.lower()) > 1}) == []
    assert len({name.lower() for name in LOWER_CASE_OF_ALLOWED}) == len(LOWER_CASE_OF_ALLOWED)


# -- links that are not floor stations inherit, as before ------------------------------------------


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_plain_link_still_inherits_the_whole_environment(shell, flags, project, child):
    write_config(project, FLOOR)

    result = launch(shell, flags, project, parent(project, child[0]), link="ideate")
    assert result.returncode == 0, result.stderr

    seen = env_of(wait_for(child[1]))

    assert {"GH_TOKEN", "GITHUB_TOKEN", "X_API_KEY", "MY_THING", "LCX_THING"} <= set(seen)
    assert seen["GH_TOKEN"] == MARKER
    assert "AIDIDIT_EXECUTOR" not in seen


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_model_env_credential_for_a_plain_link_is_accepted_as_before(shell, flags, project, child):
    plain = "link_models:\n  draft: model-a\nmodel_pins:\n  model-a: pin-a\n"
    write_config(project, plain + f"model_env:\n  model-a.GH_TOKEN: {AUTH_VALUE}\n")

    result = launch(shell, flags, project, parent(project, child[0]))

    assert result.returncode == 0, result.stderr
    assert env_of(wait_for(child[1]))["GH_TOKEN"] == AUTH_VALUE


# -- a model_env credential is refused for a floor alias -------------------------------------------


def _floor_alias_env(name: str, value: str = MARKER) -> str:
    return stations(extra=f"model_env:\n  floor-coder.{name}: {value}\n")


def _refused_line(name: str, rule: str) -> str:
    return (
        f"spawn-lane: {CONFIG}: model_env: alias 'floor-coder' sets {name}, a credential name ({rule}); "
        "a floor child holds no credentials"
    )


SUFFIX_NAMES = [
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "FOO_TOKEN",
    "foo_token",
    "MY_KEY",
    "X_API_KEY",
    "ANTHROPIC_API_KEY",
]
SUFFIX_NAMES += ["X_SECRET", "DB_PASSWORD", "Db_Password"]
NAMED_NAMES = ["TOKEN", "KEY", "secret", "PASSWORD", "SSH_AUTH_SOCK", "GIT_ASKPASS", "git_askpass"]
REFUSED = [(name, SUFFIX_RULE) for name in SUFFIX_NAMES] + [(name, NAMED_RULE) for name in NAMED_NAMES]


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize(("name", "rule"), REFUSED, ids=[name for name, _ in REFUSED])
def test_a_floor_alias_that_sets_a_credential_name_is_refused_at_load(
    shell, flags, project, child, name, rule
):
    write_config(project, _floor_alias_env(name))

    result = launch(shell, flags, project, parent(project, child[0]), flags["dry"])

    assert result.returncode == 2
    assert result.stderr.strip().splitlines()[0] == _refused_line(name, rule)
    assert MARKER not in result.stdout + result.stderr
    assert not (project / ".specify" / "aididit").exists()


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize(
    "name",
    [
        "TOKENIZER_MODE",
        "MONKEY",
        "KEYBOARD",
        "MY_KEYS",
        "SECRETARY",
        "PASSWORDS",
        "LOCAL_ENDPOINT_ALIAS",
        "TOKEN_COUNT",
    ],
)
def test_a_name_that_only_looks_like_a_credential_is_accepted(shell, flags, project, child, name):
    write_config(project, _floor_alias_env(name))

    assert launch(shell, flags, project, parent(project, child[0]), flags["dry"]).returncode == 0


# -- the one exemption: an auth variable of a local model alias ------------------------------------


def _local(name_in_env: str = "LOCAL_KEY", auth: str | None = "LOCAL_KEY", bins: Path | None = None) -> str:
    parts = [] if bins is None else [f"model_bins:\n  floor-coder: {bins}\n"]
    parts.append(f"model_env:\n  floor-coder.{name_in_env}: {AUTH_VALUE}\n")
    if auth is not None:
        parts.append(f"model_env_auth:\n  floor-coder: {auth}\n")
    return stations(pins="".join(parts))


def _auth_refused(project: Path, shell, flags, child, config: str) -> list[str]:
    write_config(project, config)
    result = launch(shell, flags, project, parent(project, child[0]), flags["dry"])
    assert result.returncode == 2
    assert AUTH_VALUE not in result.stdout + result.stderr
    return result.stderr.strip().splitlines()


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_local_alias_may_hold_its_one_named_auth_variable(shell, flags, project, child):
    other = fake_child(project / "other-child", project / "other-capture.txt")
    write_config(project, _local(bins=other))

    result = launch(shell, flags, project, parent(project, child[0]))

    assert result.returncode == 0, result.stderr
    seen = env_of(wait_for(project / "other-capture.txt"))
    assert seen["LOCAL_KEY"] == AUTH_VALUE
    assert MARKER not in "\n".join(f"{name}={value}" for name, value in seen.items())


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_second_credential_name_beside_the_exempt_one_is_still_refused(shell, flags, project, child):
    entry = f"floor-coder.LOCAL_KEY: {AUTH_VALUE}\n"
    config = _local(bins=child[0]).replace(entry, entry + "  floor-coder.OTHER_KEY: x\n")

    lines = _auth_refused(project, shell, flags, child, config)

    assert lines[0] == _refused_line("OTHER_KEY", SUFFIX_RULE)


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_name_that_differs_only_in_case_from_the_exempt_one_is_refused(shell, flags, project, child):
    lines = _auth_refused(project, shell, flags, child, _local(name_in_env="local_key", bins=child[0]))

    assert lines[0] == _refused_line("local_key", SUFFIX_RULE)


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_an_exemption_without_a_local_binary_is_refused(shell, flags, project, child):
    lines = _auth_refused(project, shell, flags, child, _local(bins=None))

    assert lines[0] == (
        f"spawn-lane: {CONFIG}: model_env_auth: alias 'floor-coder' has no model_bins entry, so it is not a "
        "local model and cannot hold an auth variable"
    )


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize(
    "name",
    [
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "SSH_AUTH_SOCK",
        "GIT_ASKPASS",
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "gh_token",
    ],
)
def test_the_exemption_never_covers_a_forge_agent_or_provider_credential(shell, flags, project, child, name):
    lines = _auth_refused(project, shell, flags, child, _local(name_in_env=name, auth=name, bins=child[0]))

    assert lines[0] == (
        f"spawn-lane: {CONFIG}: model_env_auth: alias 'floor-coder' cannot exempt {name} "
        f"(never exempt: {NEVER_EXEMPT})"
    )


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize(
    "auth", ["*_KEY", "A_KEY,B_KEY", "1BAD", "A B", "LOCAL.KEY", "LOCAL_" + chr(0x0661)], ids=str
)
def test_the_exemption_names_exactly_one_plain_variable(shell, flags, project, child, auth):
    lines = _auth_refused(project, shell, flags, child, _local(auth=auth, bins=child[0]))

    assert lines[0] == (
        f"spawn-lane: {CONFIG}: model_env_auth: alias 'floor-coder' must name one variable "
        "(letters, digits and _, not starting with a digit)"
    )


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_an_exemption_for_another_alias_does_not_cover_this_one(shell, flags, project, child):
    config = stations(pins=f"model_bins:\n  floor-coder: {child[0]}\n  other: {child[0]}\n") + (
        f"model_env:\n  floor-coder.LOCAL_KEY: {AUTH_VALUE}\nmodel_env_auth:\n  other: LOCAL_KEY\n"
    )

    lines = _auth_refused(project, shell, flags, child, config)

    assert lines[0] == _refused_line("LOCAL_KEY", SUFFIX_RULE)


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_an_exemption_for_an_alias_no_floor_station_uses_is_not_checked(shell, flags, project, child):
    write_config(project, "model_env_auth:\n  unused: GH_TOKEN\n")

    assert launch(shell, flags, project, parent(project, child[0]), flags["dry"]).returncode == 0


# -- the list itself, and the docs that justify it -------------------------------------------------


def _list(text: str, pattern: str) -> list[str]:
    match = re.search(pattern, text, re.DOTALL)
    assert match, pattern
    return re.findall(r"[A-Za-z0-9_]+", match.group(1))


def test_both_scripts_carry_the_same_allowlist_prefixes_and_unreported_names():
    bash = BASH_SCRIPT.read_text(encoding="utf-8")
    pwsh = PWSH_SCRIPT.read_text(encoding="utf-8")

    assert _list(bash, r"readonly FLOOR_ALLOWED=\(([^)]*)\)") == ALLOWED
    assert _list(pwsh, r"\$FloorAllowed = @\(([^)]*)\)") == ALLOWED
    assert _list(bash, r"readonly FLOOR_PREFIXES=\(([^)]*)\)") == PREFIXES
    assert _list(pwsh, r"\$FloorPrefixes = @\(([^)]*)\)") == PREFIXES
    assert _list(bash, r"readonly FLOOR_UNREPORTED=\(([^)]*)\)") == UNREPORTED
    assert _list(pwsh, r"\$FloorUnreported = @\(([^)]*)\)") == UNREPORTED


def test_the_allowlist_holds_no_name_a_credential_rule_would_refuse():
    names = [*ALLOWED, *[prefix + "X" for prefix in PREFIXES]]

    assert [name for name in names if CREDENTIAL_NAME.search(name.upper())] == []


def test_every_allowed_name_and_prefix_is_justified_in_the_docs():
    docs = (PACK_DIR / "shared" / "lane-runner.md").read_text(encoding="utf-8")

    missing = [name for name in [*ALLOWED, "LC_*", "AIDIDIT_*"] if f"| `{name}` |" not in docs]

    assert missing == []


# -- the caller's own environment is never changed -------------------------------------------------


@SPAWN_ONLY
@pytest.mark.skipif(PWSH is None, reason="pwsh not installed")
def test_pwsh_gives_the_caller_its_environment_back_after_a_floor_start(project, child):
    write_config(project, FLOOR)
    command = (
        f"& '{PWSH_SCRIPT}' -Lane lane-a -Link draft -PromptFile prompt.md | Out-Null; "
        "Write-Output ('GH=' + $env:GH_TOKEN); Write-Output ('HAS_PATH=' + [bool]$env:PATH); "
        "Write-Output ('X=' + $env:X_API_KEY)"
    )

    result = subprocess.run(
        [PWSH, "-NoProfile", "-NonInteractive", "-Command", command],
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=parent(project, child[0]),
        timeout=60,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[-3:] == [f"GH={MARKER}", "HAS_PATH=True", f"X={MARKER}"]
    assert env_of(wait_for(child[1]))["AIDIDIT_EXECUTOR"] == "floor"
