"""Seam 3: `gmj` run as a real program with its output redirected, as a pipe, a log file or a scheduled task gets it.

A legacy Windows code page is forced with PYTHONIOENCODING, so the tests behave the same on any machine.
"""
import json
import platform
import subprocess

import pytest

from helpers import gmj

pytestmark = pytest.mark.slow  # runs `gmj` as a program

LEGACY_CODE_PAGE = "cp1252"  # Windows' ANSI code page in Brazil and the US; it has no "→"
LEGACY_CONSOLE = {"PYTHONIOENCODING": LEGACY_CODE_PAGE, "PYTHONUTF8": "0"}


def test_doctor_redirected_to_a_file_under_a_legacy_code_page_writes_utf8(accented_workspace, tmp_path):
    log = tmp_path / "doctor.log"
    with open(log, "wb") as fh:
        done = gmj("doctor", env=LEGACY_CONSOLE, stdout=fh, stderr=subprocess.PIPE)

    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    text = log.read_bytes().decode("utf-8")  # strict: every byte in the file is UTF-8
    assert f"root={accented_workspace.resolve()}" in text


def test_an_error_redirected_under_a_legacy_code_page_stays_readable_utf8(accented_workspace, tmp_path):
    log = tmp_path / "errors.log"
    with open(log, "wb") as fh:
        done = gmj("relatório→", env=LEGACY_CONSOLE, stdout=subprocess.DEVNULL, stderr=fh)

    assert done.returncode == 2  # a usage error, reported rather than crashing
    assert "No such command 'relatório→'" in log.read_bytes().decode("utf-8")


@pytest.mark.skipif(platform.system() != "Windows", reason="scheduled-task wrappers exist only on Windows")
def test_schedule_show_gives_windows_wrappers_that_run_python_in_utf8_mode(accented_workspace):
    done = gmj("schedule", "show", env=LEGACY_CONSOLE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    wrappers = json.loads(done.stdout.decode("utf-8"))["wrappers"]
    assert len(wrappers) == 2  # run-daily and run-weekly
    for body in wrappers.values():
        assert "PYTHONUTF8=1" in body or " -X utf8 " in body  # either switches the interpreter to UTF-8 mode
