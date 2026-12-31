"""The handoff scorer (`scripts/score-handoffs.py`) prints how often each contract's check failed.

Contract: `score-handoffs.py --log FILE [--log FILE ...]` reads the HANDOFFCHECK lines that
`validate-handoff.py --log` appends, and prints one line for each (contract, version),
`contract=<name> version=<n> checks=<n> failed=<n> rate=<N.N%>`, then one footer,
`summary: pairs=<n> checks=<n> failed=<n> malformed=<n> unreadable=<n> overflow=<n>`. The rate is per check,
retries included. `checks` and `failed` in the footer are the sums of the lines shown; `overflow` counts the
valid check lines left out by the cap of 500 pairs. A line is judged only when it holds the bytes HANDOFFCHECK
(an over-long line on its first 4096 bytes); a line that holds them and is not exactly what the validator
writes is malformed, counted and never shown. Everything printed is ASCII. Exit 0 printed, 2 could not run
(nothing on stdout, one fixed line on stderr that never repeats an argument).

Characters that cannot be typed are built with chr(), so no row can hide in this file.
"""

from __future__ import annotations

import functools
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from aididit._pack import PACK_DIR

SCRIPT = PACK_DIR / "scripts" / "score-handoffs.py"
VALIDATOR = PACK_DIR / "scripts" / "validate-handoff.py"
MARKER = "leakprobeqzx"
WORD = b"HANDOFFCHECK"
FOOTER = (
    "summary: pairs={pairs} checks={checks} failed={failed} "
    "malformed={malformed} unreadable={unreadable} overflow={overflow}"
)
ROW = "contract={contract} version={version} checks={checks} failed={failed} rate={rate}"


@functools.cache
def _load() -> ModuleType:
    """Load the hyphenated script under the package's namespace: coverage matches `aididit` by module name."""
    spec = importlib.util.spec_from_file_location("aididit.pack.scripts.score_handoffs", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def check(
    contract: str = "panel-verdict",
    version: int = 1,
    failed: bool = False,
    attempt: tuple[int, int] | None = None,
    time: str = "2026-12-29T14:44Z",
) -> str:
    """One line as the validator writes it."""
    result = f"failed errors={2 if failed else 0}" if failed else "ok errors=0"
    line = f"- {time} HANDOFFCHECK contract={contract} version={version} result={result}"
    return line if attempt is None else f"{line} attempt={attempt[0]} max={attempt[1]}"


def log_file(tmp_path: Path, content: bytes | str | list, name: str = "a.log") -> Path:
    """A log made of exact bytes (a list is joined with LF and ends with one)."""
    if isinstance(content, list):
        content = "\n".join(content) + "\n"
    path = tmp_path / name
    path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
    return path


def run(*logs: Path) -> tuple[int, str, str]:
    argv = [item for path in logs for item in ("--log", str(path))]
    out, err = io.StringIO(), io.StringIO()
    code = _load().main(argv, stdout=out, stderr=err)
    assert out.getvalue().isascii(), "the score is pure ASCII"
    return code, out.getvalue(), err.getvalue()


def footer(pairs=0, checks=0, failed=0, malformed=0, unreadable=0, overflow=0) -> str:
    return FOOTER.format(**locals())


def row(contract, version, checks, failed, rate) -> str:
    return ROW.format(**locals())


def test_one_ok_check_is_one_check_with_no_failure(tmp_path):
    code, out, err = run(log_file(tmp_path, [check()]))

    assert (code, err) == (0, "")
    assert out == row("panel-verdict", 1, 1, 0, "0.0%") + "\n" + footer(1, 1, 0) + "\n"


def test_two_failed_checks_and_one_ok_make_66_7_percent(tmp_path):
    lines = [check(failed=True), check(), check(failed=True)]

    _, out, _ = run(log_file(tmp_path, lines))

    assert out == row("panel-verdict", 1, 3, 2, "66.7%") + "\n" + footer(1, 3, 2) + "\n"


def test_the_rate_is_per_check_so_every_try_of_one_handoff_counts(tmp_path):
    tries = [check(failed=True, attempt=(1, 3)), check(failed=True, attempt=(2, 3)), check(attempt=(3, 3))]

    _, out, _ = run(log_file(tmp_path, tries))

    assert out == row("panel-verdict", 1, 3, 2, "66.7%") + "\n" + footer(1, 3, 2) + "\n"


def test_a_failed_last_try_counts_as_a_failed_check(tmp_path):
    _, out, _ = run(log_file(tmp_path, [check(failed=True, attempt=(3, 3))]))

    assert out == row("panel-verdict", 1, 1, 1, "100.0%") + "\n" + footer(1, 1, 1) + "\n"


def test_lines_with_and_without_an_attempt_are_one_pair(tmp_path):
    _, out, _ = run(log_file(tmp_path, [check(), check(attempt=(1, 3)), check(attempt=(99, 99))]))

    assert out == row("panel-verdict", 1, 3, 0, "0.0%") + "\n" + footer(1, 3, 0) + "\n"


def test_versions_are_in_numeric_order_and_contracts_in_name_order(tmp_path):
    lines = [check("b-two", 10), check("b-two", 2), check("a-one", 1), check("b-two", 2, failed=True)]

    _, out, _ = run(log_file(tmp_path, lines))

    assert out.split("\n") == [
        row("a-one", 1, 1, 0, "0.0%"),
        row("b-two", 2, 2, 1, "50.0%"),
        row("b-two", 10, 1, 0, "0.0%"),
        footer(3, 4, 1),
        "",
    ]


@pytest.mark.parametrize(
    ("failed", "checks", "rate"),
    [(1, 8, "12.5%"), (1, 3, "33.3%"), (2, 3, "66.7%"), (0, 5, "0.0%"), (5, 5, "100.0%"), (1, 16, "6.3%")],
)
def test_the_rate_has_one_decimal_and_rounds_half_up(tmp_path, failed, checks, rate):
    lines = [check(failed=True)] * failed + [check()] * (checks - failed)

    _, out, _ = run(log_file(tmp_path, lines))

    assert out.split("\n")[0] == row("panel-verdict", 1, checks, failed, rate)


def test_other_ledger_entries_are_ignored_even_when_they_are_not_utf8(tmp_path):
    content = b"- 2026-12-29T14:44Z START lane=a\n\xff\xfe not text\n\n" + check().encode("utf-8") + b"\n"

    _, out, _ = run(log_file(tmp_path, content))

    assert out == row("panel-verdict", 1, 1, 0, "0.0%") + "\n" + footer(1, 1, 0) + "\n"


def hostile() -> dict[str, bytes]:
    """Lines that hold the word and are not exactly what the validator writes."""
    base = check()
    good = base.encode("utf-8")
    return {
        "esc in the name": base.replace("panel-verdict", "panel" + chr(27) + "[31m").encode("utf-8"),
        "bidi in the name": base.replace("panel-verdict", "panel" + chr(0x202E)).encode("utf-8"),
        "tag characters in the name": base.replace("panel-verdict", "p" + chr(0xE0041)).encode("utf-8"),
        "equals in the name": base.replace("panel-verdict", "a=b").encode("utf-8"),
        "space in the name": base.replace("panel-verdict", "a b").encode("utf-8"),
        "a backslash in the name": base.replace("panel-verdict", "a" + chr(92) + "n").encode("utf-8"),
        "a nul in the name": base.replace("panel-verdict", "a" + chr(0)).encode("utf-8"),
        "uppercase in the name": base.replace("panel-verdict", "Panel").encode("utf-8"),
        "an underscore in the name": base.replace("panel-verdict", "panel_verdict").encode("utf-8"),
        "a name of 65 characters": base.replace("panel-verdict", "a" * 65).encode("utf-8"),
        "a very long name": base.replace("panel-verdict", "a" * 3000).encode("utf-8"),
        "a marker as the name with a bad version": check(MARKER, "x").encode("utf-8"),
        "a unicode digit in the version": base.replace("version=1", "version=" + chr(0x663)).encode("utf-8"),
        "a leading zero in the version": base.replace("version=1", "version=01").encode("utf-8"),
        "a version of seven digits": base.replace("version=1", "version=1234567").encode("utf-8"),
        "an unknown result": base.replace("result=ok", "result=maybe").encode("utf-8"),
        "ok with errors": base.replace("errors=0", "errors=1").encode("utf-8"),
        "failed with no error": check(failed=True).replace("errors=2", "errors=0").encode("utf-8"),
        "an attempt above its max": check(attempt=(3, 2)).encode("utf-8"),
        "an attempt of 0": check(attempt=(0, 3)).encode("utf-8"),
        "an attempt of 100": check(attempt=(100, 100)).encode("utf-8"),
        "an attempt with no max": (base + " attempt=1").encode("utf-8"),
        "text after the line": (base + " note=" + MARKER).encode("utf-8"),
        "a trailing space": (base + " ").encode("utf-8"),
        "two trailing CRs": good + b"\r\r",
        "a month of 13": check(time="2026-13-29T14:44Z").encode("utf-8"),
        "a day that does not exist": check(time="2026-02-30T14:44Z").encode("utf-8"),
        "text before the dash": b"x " + good,
        "a lone CR joins two lines": good + b"\r" + good,
        "a line separator joins two lines": good + chr(0x2028).encode("utf-8") + good,
        "invalid utf-8 with the word": b"\xff\xfe " + WORD,
        "the word alone": WORD,
    }


@pytest.mark.parametrize("name", sorted(hostile()))
def test_a_line_with_the_word_that_is_not_a_check_is_malformed_and_never_shown(tmp_path, name):
    content = hostile()[name] + b"\n" + check("good-one").encode("utf-8") + b"\n"

    code, out, err = run(log_file(tmp_path, content))

    assert (code, err) == (0, "")
    assert out == row("good-one", 1, 1, 0, "0.0%") + "\n" + footer(1, 1, 0, malformed=1) + "\n"
    assert MARKER not in out


def test_a_crlf_line_and_a_last_line_without_a_newline_are_read(tmp_path):
    content = (check() + "\r\n" + check(failed=True)).encode("utf-8")

    _, out, _ = run(log_file(tmp_path, content))

    assert out == row("panel-verdict", 1, 2, 1, "50.0%") + "\n" + footer(1, 2, 1) + "\n"


def test_an_empty_log_prints_the_footer_alone(tmp_path):
    code, out, err = run(log_file(tmp_path, b""))

    assert (code, out, err) == (0, footer() + "\n", "")


@pytest.mark.parametrize(
    ("before", "after", "malformed"),
    [
        (4084, 0, 1),  # the line is exactly 4096 bytes: whole, so judged and malformed
        (4084, 1, 1),  # 4097 bytes, the word ends at byte 4096: it is in the first 4096
        (4085, 0, 0),  # 4097 bytes, the word ends at byte 4097: not in the first 4096, ignored
        (4084, 3 * 4096, 1),  # several chunks to drain
        (5 * 4096, 0, 0),  # the word is far past the first 4096 bytes
    ],
)
@pytest.mark.parametrize("ending", [b"\n", b""])
def test_an_over_long_line_is_judged_on_its_first_4096_bytes(tmp_path, before, after, malformed, ending):
    long_line = b"x" * before + WORD + b"y" * after + ending
    content = long_line + (b"" if ending == b"" else check().encode("utf-8") + b"\n")

    _, out, _ = run(log_file(tmp_path, content))

    checks = 0 if ending == b"" else 1
    assert out.split("\n")[-2] == footer(checks, checks, 0, malformed=malformed)


def test_two_logs_add_up(tmp_path):
    first = log_file(tmp_path, [check(failed=True)], "a.log")
    second = log_file(tmp_path, [check(), check("other-one")], "b.log")

    _, out, _ = run(first, second)

    assert out.split("\n") == [
        row("other-one", 1, 1, 0, "0.0%"),
        row("panel-verdict", 1, 2, 1, "50.0%"),
        footer(2, 3, 1),
        "",
    ]


def test_an_unreadable_log_is_counted_and_the_other_is_scored(tmp_path):
    folder = tmp_path / "log"
    folder.mkdir()

    code, out, err = run(folder, log_file(tmp_path, [check()]))

    assert (code, err) == (0, "")
    assert out == row("panel-verdict", 1, 1, 0, "0.0%") + "\n" + footer(1, 1, 0, unreadable=1) + "\n"


@pytest.mark.parametrize("kind", ["directory", "missing"])
def test_when_no_log_can_be_read_nothing_is_printed_and_it_exits_2(tmp_path, kind):
    path = tmp_path / "log"
    if kind == "directory":
        path.mkdir()

    code, out, err = run(path)

    assert (code, out, err) == (2, "", "score: no log could be read\n")


@pytest.mark.parametrize("argv", [[], ["--log"], [f"--{MARKER}", MARKER], ["--lo", MARKER]])
def test_a_bad_argument_exits_2_with_a_fixed_line_and_never_echoes_it(argv):
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *argv], capture_output=True, encoding="utf-8", check=False
    )

    assert (done.returncode, done.stdout) == (2, "")
    assert done.stderr.endswith("score: bad arguments\n")
    assert MARKER not in done.stderr


def test_a_bad_argument_in_process_exits_2_and_repeats_nothing(capsys):
    with pytest.raises(SystemExit) as stop:
        _load().main([f"--{MARKER}", MARKER])

    seen = capsys.readouterr()
    assert (stop.value.code, seen.out) == (2, "")
    assert seen.err.endswith("score: bad arguments\n")
    assert MARKER not in seen.err


def test_a_crash_exits_2_naming_only_its_type(tmp_path, monkeypatch):
    def boom(*_):
        raise RuntimeError(MARKER)

    monkeypatch.setattr(_load(), "_rate", boom)

    code, out, err = run(log_file(tmp_path, [check()]))

    assert (code, out, err) == (2, "", "score: crashed: RuntimeError\n")


def test_pairs_past_the_cap_are_counted_as_overflow_and_not_shown(tmp_path):
    names = [f"c{number:03d}" for number in range(501)]
    lines = [check(name, failed=True) for name in names] + [check(names[0]), check(names[500])]

    _, out, _ = run(log_file(tmp_path, lines))

    shown = out.split("\n")[:-2]
    assert len(shown) == 500
    assert shown[0] == row("c000", 1, 2, 1, "50.0%")
    assert out.split("\n")[-2] == footer(500, 501, 500, overflow=2)


def test_the_footer_checks_and_failed_are_the_sums_of_the_lines_shown(tmp_path):
    lines = [check("a-one", failed=True), check("a-one"), check("b-two", 3, failed=True), check("b-two", 3)]
    lines += [check("c-three", 2)] * 4 + ["- 2026-12-29T14:44Z HANDOFFCHECK nonsense"]

    _, out, _ = run(log_file(tmp_path, lines))

    shown = [dict(part.split("=") for part in text.split(" ")) for text in out.split("\n")[:-2]]
    assert (sum(int(r["checks"]) for r in shown), sum(int(r["failed"]) for r in shown)) == (8, 2)
    assert out.split("\n")[-2] == footer(3, 8, 2, malformed=1)


def test_the_scorer_reads_what_the_validator_writes(tmp_path):
    log = tmp_path / "handoffs.log"
    handoff = tmp_path / "handoff.json"
    handoff.write_text("{}", encoding="utf-8")
    contract = json.loads((PACK_DIR / "contracts" / "panel-verdict.json").read_text(encoding="utf-8"))

    check_it = [sys.executable, str(VALIDATOR), "--contract", "panel-verdict", str(handoff)]
    for attempt in (1, 2, 3):
        done = subprocess.run(
            [*check_it, "--log", str(log), "--attempt", str(attempt), "--root", str(tmp_path)],
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        assert done.returncode == (1 if attempt < 3 else 3)

    _, out, _ = run(log)

    assert out.split("\n") == [row("panel-verdict", contract["version"], 3, 3, "100.0%"), footer(1, 3, 3), ""]
