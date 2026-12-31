"""Feature: one ledger the resume scan cannot read never stops it, whatever the reason.

Only `UnicodeDecodeError` was caught when a ledger was read, so a ledger that is a directory, one without read
permission, a looping link or any other `OSError` ended the scan with a traceback and no line for any lane.

Acceptance criteria
- Given a ledger that cannot be read for any reason, when the scan runs, then it prints
  `UNREADABLE <lane> ledger.md reason=<ExceptionClass>`: the class name of the exception and nothing
  it said, and nothing of the ledger.
- Given such a ledger among others, when the scan runs, then the other ledgers are scanned and
  printed as usual, and an unreadable ledger alone never makes the exit code 1.
- The lane name is shown through the script's escape.
"""

from __future__ import annotations

import os
import sys

import pytest

from tests.pack.test_resume_scan import HOSTILE_LANES, _lane, _module, _run

POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX permissions or links")
NOT_ROOT = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0, reason="root can read a file whatever its permissions"
)
SECRET = "secret-path-and-contents"


@pytest.fixture(scope="module")
def scan():
    return _module()


def _good_lanes(lanes):
    _lane(lanes, "l1-a", "SPAWNED lane=l1-a link=draft pid=1")
    _lane(lanes, "l9-z", "FINISH link=draft outcome=handoff")


def _unreadable_between_two_good_lanes(scan, lanes, capsys):
    code = scan.main(["--lanes-dir", str(lanes)], is_alive=lambda p, b: False)
    return capsys.readouterr().out.split("\n")[:-1], code


def test_a_ledger_that_is_a_directory_is_reported_by_its_class_and_the_others_still_print(
    scan, tmp_path, capsys
):
    lanes = tmp_path / "lanes"
    _good_lanes(lanes)
    (lanes / "l5-dir").mkdir()
    (lanes / "l5-dir" / "ledger.md").mkdir()
    reason = "PermissionError" if sys.platform == "win32" else "IsADirectoryError"

    out, code = _unreadable_between_two_good_lanes(scan, lanes, capsys)

    assert out == [
        "RESUME l1-a draft cut-off=1",
        f"UNREADABLE l5-dir ledger.md reason={reason}",
        "NEXT l9-z iterate",
    ]
    assert code == 1


@NOT_ROOT
def test_a_ledger_without_read_permission_is_reported_by_its_class_and_the_others_still_print(
    scan, tmp_path, capsys
):
    lanes = tmp_path / "lanes"
    _good_lanes(lanes)
    folder = _lane(lanes, "l5-locked", "SPAWNED lane=l5-locked link=draft pid=5")
    (folder / "ledger.md").chmod(0)

    try:
        out, code = _unreadable_between_two_good_lanes(scan, lanes, capsys)
    finally:
        (folder / "ledger.md").chmod(0o600)

    assert out == [
        "RESUME l1-a draft cut-off=1",
        "UNREADABLE l5-locked ledger.md reason=PermissionError",
        "NEXT l9-z iterate",
    ]
    assert code == 1


@POSIX_ONLY
def test_a_ledger_that_is_a_link_to_itself_is_reported_by_its_class_and_the_others_still_print(
    scan, tmp_path, capsys
):
    lanes = tmp_path / "lanes"
    _good_lanes(lanes)
    (lanes / "l5-loop").mkdir()
    (lanes / "l5-loop" / "ledger.md").symlink_to("ledger.md")
    if "l5-loop" not in [path.parent.name for path in lanes.glob("*/ledger.md")]:
        pytest.skip("this Python's glob does not list a link that loops")

    out, code = _unreadable_between_two_good_lanes(scan, lanes, capsys)

    assert out == [
        "RESUME l1-a draft cut-off=1",
        "UNREADABLE l5-loop ledger.md reason=OSError",
        "NEXT l9-z iterate",
    ]
    assert code == 1


class OddOSError(OSError):
    """An OSError subclass with a name of its own."""


@pytest.mark.parametrize(
    "error", [OSError, PermissionError, FileNotFoundError, IsADirectoryError, OddOSError]
)
def test_the_reason_is_the_class_name_only_never_what_the_exception_said(
    scan, tmp_path, capsys, monkeypatch, error
):
    lanes = tmp_path / "lanes"
    _good_lanes(lanes)
    _lane(lanes, "l5-bad", "SPAWNED lane=l5-bad link=draft pid=5")
    real = scan.read_exact

    def read(path):
        if path.parent.name == "l5-bad":
            raise error(SECRET, str(path))
        return real(path)

    monkeypatch.setattr(scan, "read_exact", read)

    out, code = _unreadable_between_two_good_lanes(scan, lanes, capsys)

    assert out == [
        "RESUME l1-a draft cut-off=1",
        f"UNREADABLE l5-bad ledger.md reason={error.__name__}",
        "NEXT l9-z iterate",
    ]
    assert SECRET not in "".join(out) and str(lanes) not in "".join(out)
    assert code == 1


def test_an_unreadable_ledger_alone_does_not_make_the_exit_code_1(scan, tmp_path, capsys, monkeypatch):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l5-bad", "SPAWNED lane=l5-bad link=draft pid=5")
    monkeypatch.setattr(scan, "read_exact", lambda path: (_ for _ in ()).throw(OSError(SECRET)))

    out, code = _unreadable_between_two_good_lanes(scan, lanes, capsys)

    assert out == ["UNREADABLE l5-bad ledger.md reason=OSError"]
    assert code == 0 and "UNREADABLE" not in scan.ACTIONABLE


def test_a_ledger_that_is_not_utf8_keeps_its_own_reason(scan, tmp_path, capsys):
    lanes = tmp_path / "lanes"
    (lanes / "l5-bad").mkdir(parents=True)
    (lanes / "l5-bad" / "ledger.md").write_bytes(b"\xff\xfe\n")

    out, _ = _unreadable_between_two_good_lanes(scan, lanes, capsys)

    assert out == ["UNREADABLE l5-bad ledger.md reason=not-utf-8"]


def test_an_unreadable_ledger_takes_no_batch_slot_whatever_the_reason(scan, tmp_path, monkeypatch):
    lanes = tmp_path / "lanes"
    _lane(lanes, "l1-a", "SPAWNED lane=l1-a link=draft pid=1")
    _lane(lanes, "l2-bad", "SPAWNED lane=l2-bad link=draft pid=2")
    _lane(lanes, "l3-c", "SPAWNED lane=l3-c link=draft pid=3")
    real = scan.read_exact
    monkeypatch.setattr(
        scan,
        "read_exact",
        lambda path: (_ for _ in ()).throw(OSError(SECRET)) if path.parent.name == "l2-bad" else real(path),
    )

    assert _run(scan, lanes, batch_size=1, max_parallel=1) == [
        "RESUME l1-a draft cut-off=1 batch=1",
        "UNREADABLE l2-bad ledger.md reason=OSError",
        "RESUME l3-c draft cut-off=1 batch=2",
    ]


@pytest.mark.parametrize(("name", "shown"), HOSTILE_LANES)
def test_a_lane_folder_name_is_shown_escaped_in_an_oserror_report(
    scan, tmp_path, capsys, monkeypatch, name, shown
):
    lanes = tmp_path / "lanes"
    try:
        _lane(lanes, name, "SPAWNED lane=x link=draft pid=1")
    except OSError:
        pytest.skip("this platform cannot make a folder with that name")
    monkeypatch.setattr(scan, "read_exact", lambda path: (_ for _ in ()).throw(OSError(SECRET)))

    out, code = _unreadable_between_two_good_lanes(scan, lanes, capsys)

    assert out == [f"UNREADABLE {shown} ledger.md reason=OSError"]
    assert code == 0
