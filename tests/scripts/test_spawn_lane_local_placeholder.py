"""A floor alias with a local endpoint may carry the one fixed placeholder key; a real credential never.

Claude Code wants a key even when it talks to a model server on this machine or on the internal floor
network, and the server checks none: the proven local-model recipe sets `ANTHROPIC_API_KEY=local`. A floor
child holds no credentials, so the spawn scripts refuse every `model_env` name that looks like one,
`ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` included. The one exception, and it is narrow: for exactly
those two names, a value that is exactly `local` (as written in the config, no quotes, no padding, upper and
lower case matter) on an alias whose own `ANTHROPIC_BASE_URL` (the same alias, the same config) points at a
local endpoint: `localhost`, a literal `127.x.x.x`, `[::1]`, or a bare one-word host name such as
`floor-coder`, with an `http` or `https` scheme, an optional port and an optional path. Everything else is
refused as before, with the same fixed message that never echoes a value.

Acceptance criteria
- Given a floor alias with a local endpoint, when the config sets `ANTHROPIC_API_KEY` or
  `ANTHROPIC_AUTH_TOKEN` to `local`, then the config loads and the child gets exactly that value (and not
  the caller's).
- Given any other value, or the placeholder with a remote, missing or other alias's endpoint, or any other
  credential name with the placeholder, then the config is refused at load, exit 2, nothing started, no value
  echoed.
- Given the bash and PowerShell scripts, when they get the same config, then they decide the same: every row
  runs against both.

Every row uses a fake child and values built here; nothing touches a network.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.scripts.test_spawn_lane import SHELLS
from tests.scripts.test_spawn_lane_floor_env import (
    CONFIG,
    MARKER,
    NAMED_RULE,
    SUFFIX_RULE,
    _refused_line,
    launch,
    parent,
)
from tests.scripts.test_spawn_lane_models import SPAWN_ONLY, env_of, fake_child, wait_for
from tests.scripts.test_spawn_lane_stations import stations

KEY = "ANTHROPIC_API_KEY"
TOKEN = "ANTHROPIC_AUTH_TOKEN"
URL = "ANTHROPIC_BASE_URL"
LOCAL_URL = "http://localhost:8000"
# a value that looks like a real key, built at run time from fragments so no such string is typed here
REAL_LOOKING = "-".join(["sk", "ant", "api03"]) + "x" * 24
AT = chr(0x40)  # spelled by code, so no row looks like a mail address to the repo scan
TAGS = "".join(chr(0xE0000 + ord(c)) for c in "local")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "prompt.md").write_text("Handoff: carry on.", encoding="utf-8")
    return tmp_path


@pytest.fixture
def child(project: Path) -> tuple[Path, Path]:
    capture = project / "child-capture.txt"
    return fake_child(project / "fake-child", capture), capture


def model_env(*entries: str) -> str:
    """A config with one floor station on `floor-coder` and these `model_env` lines (`alias.NAME: value`)."""
    return stations(extra="model_env:\n" + "".join(f"  {entry}\n" for entry in entries))


def key(value: str = "local", name: str = KEY, alias: str = "floor-coder") -> str:
    return f"{alias}.{name}: {value}"


def url(value: str = LOCAL_URL, alias: str = "floor-coder") -> str:
    return f"{alias}.{URL}: {value}"


def run(shell, flags, project: Path, child, config: str):
    (project / CONFIG).parent.mkdir(parents=True, exist_ok=True)
    (project / CONFIG).write_text(config, encoding="utf-8", newline="")
    return launch(shell, flags, project, parent(project, child[0]), flags["dry"])


def refused_line(name: str = KEY, rule: str = SUFFIX_RULE) -> str:
    return _refused_line(name, rule)


def assert_refused(result, project: Path, name: str = KEY, rule: str = SUFFIX_RULE, *values: str):
    assert result.returncode == 2, result.stdout
    assert result.stderr.strip().splitlines()[0] == refused_line(name, rule)
    shown = result.stdout + result.stderr
    assert MARKER not in shown
    for value in values:
        assert value not in shown, "a refusal never echoes a value"
    assert all(32 <= ord(c) <= 126 or c in "\r\n" for c in shown), "and nothing but printable ASCII"
    assert not (project / ".specify" / "aididit").exists(), "nothing was started"


# -- the placeholder is accepted on a local endpoint -----------------------------------------------

LOCAL_ENDPOINTS = [
    "http://127.0.0.1:8000",
    "http://127.0.0.1",
    "http://127.1.2.3:9",
    "http://127.255.255.254/",
    "http://localhost",
    "http://localhost:8000/v1",
    "https://localhost:8443/v1/",
    "http://[::1]:8000",
    "http://[::1]/v1",
    "http://floor-coder:8000",
    "http://floor-auditor:8000/v1",
    "http://floor-coder",
    "https://floor-coder:8000/a/b?c=d",
]


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize("name", [KEY, TOKEN])
@pytest.mark.parametrize("endpoint", LOCAL_ENDPOINTS)
def test_the_placeholder_is_accepted_on_a_local_endpoint(shell, flags, project, child, name, endpoint):
    result = run(shell, flags, project, child, model_env(key(name=name), url(endpoint)))

    assert result.returncode == 0, result.stderr
    assert f"DRY-RUN-ENV: {name}=local" in result.stdout.split("\n")
    assert MARKER not in result.stdout + result.stderr


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_both_names_may_carry_the_placeholder_on_one_alias(shell, flags, project, child):
    result = run(shell, flags, project, child, model_env(key(), key(name=TOKEN), url()))

    assert result.returncode == 0, result.stderr
    assert "DRY-RUN-ENV: ANTHROPIC_API_KEY=local" in result.stdout
    assert "DRY-RUN-ENV: ANTHROPIC_AUTH_TOKEN=local" in result.stdout


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize(
    "line",
    [
        "floor-coder.ANTHROPIC_API_KEY:   local",
        "floor-coder.ANTHROPIC_API_KEY: local  # the fixed placeholder",
        "floor-coder.ANTHROPIC_API_KEY:\tlocal",
    ],
    ids=["extra-space-after-colon", "trailing-comment", "tab-after-colon"],
)
def test_the_spacing_around_the_value_of_a_line_does_not_matter(shell, flags, project, child, line):
    result = run(shell, flags, project, child, model_env(line, url()))

    assert result.returncode == 0, result.stderr
    assert "DRY-RUN-ENV: ANTHROPIC_API_KEY=local" in result.stdout


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_the_url_may_come_before_or_after_the_key_and_the_alias_may_have_other_entries(
    shell, flags, project, child
):
    config = model_env(url(), "floor-coder.ANTHROPIC_MODEL: floor-coder", key())

    assert run(shell, flags, project, child, config).returncode == 0


@SPAWN_ONLY
@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize("name", [KEY, TOKEN])
def test_the_child_gets_exactly_the_placeholder_and_not_the_callers_value(shell, flags, project, child, name):
    base = model_env(key(name=name), url("http://127.0.0.1:8000"))
    other = fake_child(project / "other-child", project / "other-capture.txt")
    config = base.replace("model_env:", f"model_bins:\n  floor-coder: {other}\nmodel_env:", 1)
    (project / CONFIG).parent.mkdir(parents=True, exist_ok=True)
    (project / CONFIG).write_text(config, encoding="utf-8", newline="")
    environment = parent(project, child[0], **{name: MARKER})

    result = launch(shell, flags, project, environment)

    assert result.returncode == 0, result.stderr
    seen = env_of(wait_for(project / "other-capture.txt"))
    assert seen[name] == "local"
    assert MARKER not in "\n".join(f"{n}={v}" for n, v in seen.items())
    assert seen["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:8000"


# -- refused: an endpoint that is not local --------------------------------------------------------

NOT_LOCAL = [
    ("remote-name", "https://api.example.com"),
    ("remote-name-and-port", "https://api.example.com:443/v1"),
    ("public-ip", "http://8.8.8.8:8000"),
    ("dotted-name", "http://llm.internal.example"),
    ("localhost-prefix", "http://localhost.evil.example"),
    ("loopback-prefix", "http://127.0.0.1.evil.example"),
    ("userinfo", "http://user@localhost"),
    ("userinfo-and-password", "http://user:pass@localhost:8000"),
    ("userinfo-hiding-the-host", "http://localhost" + AT + "evil.example"),
    ("fragment-hiding-the-host", "http://localhost#" + AT + "evil.example"),
    ("any-address", "http://0.0.0.0:8000"),
    ("private-ten", "http://10.0.0.5"),
    ("private-192", "http://192.168.1.1:8000"),
    ("link-local", "http://169.254.169.254"),
    ("loopback-leading-zero", "http://127.0.0.01"),
    ("loopback-octet-too-big", "http://127.0.0.256"),
    ("loopback-three-parts", "http://127.1"),
    ("decimal-ip", "http://2130706433"),
    ("hex-ip", "http://0x7f000001"),
    ("digit-only-label", "http://10"),
    ("trailing-dot", "http://localhost."),
    ("upper-case-host", "http://LOCALHOST"),
    ("upper-case-floor-host", "http://Floor-Coder:8000"),
    ("upper-case-scheme", "HTTP://localhost"),
    ("mixed-case-scheme", "Http://localhost"),
    ("other-scheme", "ftp://localhost"),
    ("no-scheme", "localhost:8000"),
    ("scheme-relative", "//localhost"),
    ("percent-encoded-host", "http://%6cocalhost"),
    ("percent-encoded-dot", "http://localhost%2eevil.example"),
    ("underscore-host", "http://floor_coder"),
    ("leading-hyphen-host", "http://-floor"),
    ("digit-first-host", "http://1floor"),
    ("ipv6-other", "http://[::2]"),
    ("ipv6-mapped", "http://[::ffff:127.0.0.1]"),
    ("ipv6-unclosed", "http://[::1"),
    ("query-without-path", "http://localhost?next=http://evil.example"),
    ("empty-port", "http://localhost:"),
    ("zero-port", "http://localhost:0"),
    ("port-with-letters", "http://localhost:80a"),
    ("space-in-url", "http://localhost /x"),
    ("backslash", "http://localhost\\" + AT + "evil.example"),
    ("tag-characters", "http://local" + chr(0xE0041) + "host"),
    ("bidi-override", "http://localhost" + chr(0x202E) + ".evil.example"),
    ("accented-host", "http://l" + chr(0xF6) + "calhost"),
    ("empty", ""),
    ("only-the-scheme", "http://"),
]


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize("name", [KEY, TOKEN])
@pytest.mark.parametrize("endpoint", [pytest.param(value, id=id_) for id_, value in NOT_LOCAL])
def test_the_placeholder_is_refused_when_the_endpoint_is_not_local(
    shell, flags, project, child, name, endpoint
):
    result = run(shell, flags, project, child, model_env(key(name=name), url(endpoint)))

    assert_refused(result, project, name, SUFFIX_RULE, "local")


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize("name", [KEY, TOKEN])
def test_the_placeholder_is_refused_with_no_endpoint(shell, flags, project, child, name):
    result = run(shell, flags, project, child, model_env(key(name=name)))

    assert_refused(result, project, name, SUFFIX_RULE, "local")


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_the_endpoint_of_another_alias_does_not_count(shell, flags, project, child):
    config = model_env(key(), url(alias="other"))

    assert_refused(run(shell, flags, project, child, config), project, KEY, SUFFIX_RULE, "local")


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_local_endpoint_on_another_alias_does_not_cover_a_remote_one_on_this_alias(
    shell, flags, project, child
):
    config = model_env(key(), url("https://api.example.com"), url(alias="other"))

    assert_refused(run(shell, flags, project, child, config), project, KEY, SUFFIX_RULE, "local")


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize(
    "variant", ["anthropic_base_url", "Anthropic_Base_Url", "ANTHROPIC_BASE_URLS", "BASE_URL"]
)
def test_only_the_exact_endpoint_name_counts(shell, flags, project, child, variant):
    config = model_env(key(), f"floor-coder.{variant}: {LOCAL_URL}")

    assert_refused(run(shell, flags, project, child, config), project, KEY, SUFFIX_RULE, "local")


# -- refused: a value that is not exactly the placeholder ------------------------------------------

OTHER_VALUES = [
    ("capital-first", "Local"),
    ("all-capitals", "LOCAL"),
    ("longer", "locale"),
    ("with-a-suffix", "local1"),
    ("with-a-prefix", "xlocal"),
    ("host-name", "localhost"),
    ("leading-space-in-quotes", '" local"'),
    ("trailing-space-in-quotes", "'local '"),
    ("double-quoted", '"local"'),
    ("single-quoted", "'local'"),
    ("double-double-quoted", '""local""'),
    ("hyphenated", "local-key"),
    ("joined-by-a-hash", "local#x"),
    ("looks-like-a-real-key", REAL_LOOKING),
    ("the-callers-marker", MARKER),
    ("a-number", "1"),
    ("a-word", "none"),
    ("tag-characters", TAGS),
    ("tag-characters-after", "local" + chr(0xE0041)),
    ("bidi-override", "lo" + chr(0x202E) + "cal"),
    ("zero-width", "lo" + chr(0x200B) + "cal"),
    ("full-width", "".join(chr(0xFF00 + ord(c) - 0x20) for c in "local")),
    ("accented", "l" + chr(0xF6) + "cal"),
    ("empty", ""),
    ("empty-quotes", '""'),
]


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize("name", [KEY, TOKEN])
@pytest.mark.parametrize("value", [pytest.param(value, id=id_) for id_, value in OTHER_VALUES])
def test_any_other_value_is_refused_even_on_a_local_endpoint(shell, flags, project, child, name, value):
    result = run(shell, flags, project, child, model_env(key(value, name=name), url()))

    echoed = [value] if len(value) > 3 else []
    assert_refused(result, project, name, SUFFIX_RULE, *echoed)


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize("name", [KEY, TOKEN])
def test_any_other_value_is_refused_on_a_remote_endpoint_too_and_never_echoed(
    shell, flags, project, child, name
):
    config = model_env(key(REAL_LOOKING, name=name), url("https://api.example.com"))

    assert_refused(run(shell, flags, project, child, config), project, name, SUFFIX_RULE, REAL_LOOKING)


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_one_bad_name_among_two_good_ones_is_the_one_refused(shell, flags, project, child):
    config = model_env(key(), key(REAL_LOOKING, name=TOKEN), url())

    assert_refused(run(shell, flags, project, child, config), project, TOKEN, SUFFIX_RULE, REAL_LOOKING)


# -- refused: the placeholder on any other credential name, and the names that stay refused --------

OTHER_NAMES = [
    ("OPENAI_API_KEY", SUFFIX_RULE),
    ("X_API_KEY", SUFFIX_RULE),
    ("MY_KEY", SUFFIX_RULE),
    ("GH_TOKEN", SUFFIX_RULE),
    ("GITHUB_TOKEN", SUFFIX_RULE),
    ("ANTHROPIC_SECRET", SUFFIX_RULE),
    ("ANTHROPIC_PASSWORD", SUFFIX_RULE),
    ("SSH_AUTH_SOCK", NAMED_RULE),
    ("GIT_ASKPASS", NAMED_RULE),
    ("TOKEN", NAMED_RULE),
    ("KEY", NAMED_RULE),
    ("anthropic_api_key", SUFFIX_RULE),
    ("Anthropic_Api_Key", SUFFIX_RULE),
    ("anthropic_auth_token", SUFFIX_RULE),
]


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
@pytest.mark.parametrize(("name", "rule"), OTHER_NAMES, ids=[name for name, _ in OTHER_NAMES])
def test_the_placeholder_does_not_open_any_other_credential_name(shell, flags, project, child, name, rule):
    result = run(shell, flags, project, child, model_env(key(name=name), url()))

    assert_refused(result, project, name, rule, "local")


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_a_second_credential_name_beside_a_placeholder_that_is_allowed_is_still_refused(
    shell, flags, project, child
):
    config = model_env(key(), url(), key(name="OPENAI_API_KEY"))

    assert_refused(run(shell, flags, project, child, config), project, "OPENAI_API_KEY", SUFFIX_RULE, "local")


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_the_exemption_list_still_cannot_name_the_two_anthropic_variables(shell, flags, project, child):
    config = model_env(key(), url()) + f"model_env_auth:\n  floor-coder: {KEY}\n"
    config = config.replace("model_env:", f"model_bins:\n  floor-coder: {child[0]}\nmodel_env:", 1)

    result = run(shell, flags, project, child, config)

    assert result.returncode == 2
    assert (
        result.stderr.strip()
        .splitlines()[0]
        .startswith(
            f"spawn-lane: {CONFIG}: model_env_auth: alias 'floor-coder' cannot exempt {KEY} (never exempt: "
        )
    )
    assert not (project / ".specify" / "aididit").exists()


@pytest.mark.parametrize(("shell", "flags"), SHELLS)
def test_the_placeholder_is_only_for_a_floor_alias_that_a_floor_station_uses(shell, flags, project, child):
    config = stations(extra=f"model_env:\n  {key(alias='unused')}\n  {url(alias='unused')}\n")

    assert run(shell, flags, project, child, config).returncode == 0
