"""Seam 3: `gmj` run as a real program with its output redirected, as a pipe, a log file or a scheduled task gets it.

A legacy Windows code page is forced with PYTHONIOENCODING, so the tests behave the same on any machine.
"""
import json
import os
import platform
import shutil
import subprocess
import sys

import pytest

LEGACY_CODE_PAGE = "cp1252"  # Windows' ANSI code page in Brazil and the US; it has no "→"


@pytest.fixture()
def accented_workspace(workspace):
    """The throwaway workspace, moved into a folder whose name holds accents and symbols."""
    root = workspace / "busca de emprego — São Paulo → remoto"
    root.mkdir()
    for part in ("config", "profile", "data"):
        shutil.move(str(workspace / part), str(root / part))
    # keep every AI provider out of reach: doctor must not call a real one
    (root / "config" / "settings.local.yaml").write_text("llm:\n  provider: none\n", encoding="utf-8")
    return root


def run_gmj(root, *args, stdout, stderr):
    env = {**os.environ, "GMJ_HOME": str(root), "PYTHONIOENCODING": LEGACY_CODE_PAGE, "PYTHONUTF8": "0"}
    return subprocess.run([sys.executable, "-m", "give_me_jobs.cli", *args], cwd=root, env=env,
                          stdout=stdout, stderr=stderr, timeout=180)


def test_doctor_redirected_to_a_file_under_a_legacy_code_page_writes_utf8(accented_workspace, tmp_path):
    log = tmp_path / "doctor.log"
    with open(log, "wb") as fh:
        done = run_gmj(accented_workspace, "doctor", stdout=fh, stderr=subprocess.PIPE)

    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    text = log.read_bytes().decode("utf-8")  # strict: every byte in the file is UTF-8
    assert f"root={accented_workspace.resolve()}" in text


def test_an_error_redirected_under_a_legacy_code_page_stays_readable_utf8(accented_workspace, tmp_path):
    log = tmp_path / "errors.log"
    with open(log, "wb") as fh:
        done = run_gmj(accented_workspace, "relatório→", stdout=subprocess.DEVNULL, stderr=fh)

    assert done.returncode == 2  # a usage error, reported rather than crashing
    assert "No such command 'relatório→'" in log.read_bytes().decode("utf-8")


@pytest.mark.skipif(platform.system() != "Windows", reason="scheduled-task wrappers exist only on Windows")
def test_schedule_show_gives_windows_wrappers_that_run_python_in_utf8_mode(accented_workspace):
    done = run_gmj(accented_workspace, "schedule", "show", stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    wrappers = json.loads(done.stdout.decode("utf-8"))["wrappers"]
    assert len(wrappers) == 2  # run-daily and run-weekly
    for body in wrappers.values():
        assert "PYTHONUTF8=1" in body or " -X utf8 " in body  # either switches the interpreter to UTF-8 mode
