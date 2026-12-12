"""Setup's desktop shortcut on Windows: "give-me-jobs" opens the Job board with no console window, reusing the board
when it is already running.

Every shortcut here goes to a folder the test makes: no test touches the real Desktop (conftest points GMJ_DESKTOP
at a folder the test owns), and the program a shortcut starts records the pages it would open instead of opening a
browser."""
import base64
import json
import os
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import pytest

from helpers import offline

pytestmark = pytest.mark.skipif(os.name != "nt", reason="the desktop shortcut is Windows only")

READ_SHORTCUT = r"""
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$file = Get-Item -LiteralPath $env:LNK
$link = (New-Object -ComObject Shell.Application).Namespace($file.DirectoryName).ParseName($file.Name).GetLink
@{target = $link.Path; arguments = $link.Arguments; folder = $link.WorkingDirectory} | ConvertTo-Json
"""


def read_shortcut(path: Path) -> dict:
    """What Windows starts when the shortcut is opened: its target program, arguments and starting folder."""
    script = base64.b64encode(READ_SHORTCUT.encode("utf-16-le")).decode()
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", script],
                          env={**os.environ, "LNK": str(path)}, capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr.decode("oem", "replace")
    return json.loads(done.stdout.decode("utf-8-sig"))


def subsystem(program: Path) -> str:
    """The Windows subsystem a program runs in: "console" ones open a console window, "windows" ones don't."""
    data = program.read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    assert data[pe:pe + 4] == b"PE\0\0", f"{program} is not a Windows program"
    return {2: "windows", 3: "console"}[struct.unpack_from("<H", data, pe + 24 + 68)[0]]


BROWSER_GUARD = '''
"""Loaded first by the program the test starts: the pages it opens are recorded, never shown in a real browser."""
import os, webbrowser


def _record(url, *args, **kwargs):
    with open(os.environ["GMJ_TEST_OPENED"], "a", encoding="utf-8") as fh:
        fh.write(url + "\\n")
    return True


webbrowser.open = webbrowser.open_new = webbrowser.open_new_tab = _record
'''


class Opened:
    """The pages the programs a test launches asked the browser to open, in order."""

    def __init__(self, folder: Path):
        folder.mkdir()
        (folder / "sitecustomize.py").write_text(BROWSER_GUARD, encoding="utf-8")
        self.folder, self.file = folder, folder / "opened.txt"

    def pages(self) -> list[str]:
        return self.file.read_text(encoding="utf-8").splitlines() if self.file.exists() else []

    def wait_for(self, count: int, program: subprocess.Popen, seconds: float = 60) -> list[str]:
        deadline = time.monotonic() + seconds
        while len(self.pages()) < count and program.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
        return self.pages()


def launch(path: Path, opened: Opened) -> subprocess.Popen:
    """Open the shortcut the way Windows does: its program, with its arguments, in its folder, with no console and
    no standard streams. Nothing tells it where the project is but that folder."""
    link = read_shortcut(path)
    env = {k: v for k, v in os.environ.items() if k not in ("GMJ_HOME", "PYTHONPATH")}
    env = offline({**env, "PYTHONPATH": str(opened.folder), "GMJ_TEST_OPENED": str(opened.file)})
    return subprocess.Popen(f'"{link["target"]}" {link["arguments"]}', cwd=link["folder"], env=env)


@pytest.fixture()
def desktop(tmp_path, monkeypatch):
    """A stand-in for the Candidate's Desktop, with accents in its name like a OneDrive "Área de Trabalho"."""
    folder = tmp_path / "OneDrive" / "Área de Trabalho"
    folder.mkdir(parents=True)
    monkeypatch.setenv("GMJ_DESKTOP", str(folder))
    return folder


def test_the_setup_step_puts_the_shortcut_to_this_folders_board_on_the_desktop(accented_workspace, desktop, capsys):
    from give_me_jobs.board import shortcut

    shortcut.main([str(accented_workspace)])  # setup's step: python -m give_me_jobs.board.shortcut .
    shortcut.main([str(accented_workspace)])  # and setup run again

    assert [p.name for p in desktop.iterdir()] == ["give-me-jobs.lnk"]
    assert Path(read_shortcut(desktop / "give-me-jobs.lnk")["folder"]) == accented_workspace
    assert capsys.readouterr().out.count("give-me-jobs.lnk") == 2  # it says where the shortcut is, each time


def test_without_gmj_desktop_the_shortcut_goes_to_the_desktop_windows_shows(monkeypatch):
    """The Desktop Windows shows, wherever it lives (OneDrive moves it). Only where it is: no shortcut is made."""
    from give_me_jobs.board import shortcut
    monkeypatch.delenv("GMJ_DESKTOP")
    shown = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false; "
                            "[Environment]::GetFolderPath('Desktop')"], capture_output=True, timeout=60)

    assert shortcut.desktop() == Path(shown.stdout.decode("utf-8").strip())


def test_the_shortcut_starts_the_board_from_this_folder_with_no_console_window(accented_workspace, desktop):
    from give_me_jobs.board import shortcut

    path = shortcut.create(accented_workspace, desktop)

    assert [p.name for p in desktop.iterdir()] == ["give-me-jobs.lnk"] and path == desktop / "give-me-jobs.lnk"
    link = read_shortcut(path)
    assert Path(link["folder"]) == accented_workspace
    assert Path(link["target"]).parent == Path(sys.executable).parent  # the Python setup installed, windowless
    assert subsystem(Path(link["target"])) == "windows"
    assert link["arguments"] == "-m give_me_jobs.cli ui"  # the same entry point as `gmj ui`


@pytest.mark.slow
def test_launching_the_shortcut_opens_the_board_and_launching_it_again_reuses_it(workspace, desktop, tmp_path):
    from give_me_jobs.board import server, shortcut
    from give_me_jobs.config import load_settings
    path = shortcut.create(workspace, desktop)
    opened = Opened(tmp_path / "browser")

    first = launch(path, opened)
    try:
        [page] = opened.wait_for(1, first)
        assert first.poll() is None, "the board stops when it should keep running"
        assert server.running(load_settings(workspace), server.PORTS) == page  # this workspace's board, serving

        again = launch(path, opened)

        assert again.wait(timeout=60) == 0  # it only opened the board already running, and left
        assert opened.pages() == [page, page]
        assert first.poll() is None
    finally:
        first.kill()
        first.wait(timeout=30)


def _dead_ports(n: int) -> list[int]:
    """`n` loopback ports nothing listens on (free a moment ago). Windows takes about 2 s to refuse each one."""
    sockets = [socket.socket() for _ in range(n)]
    for s in sockets:
        s.bind(("127.0.0.1", 0))
    ports = [s.getsockname()[1] for s in sockets]
    for s in sockets:
        s.close()
    return ports


def test_the_board_opens_promptly_when_none_is_running_yet(workspace, browser_opened):
    """Nothing on the screen shows the shortcut working until the browser opens, so it must not keep the Candidate
    waiting (and double-clicking again) while it looks for a board already running."""
    from give_me_jobs.board import server
    from give_me_jobs.config import load_settings
    ports = _dead_ports(len(server.PORTS))
    started = time.monotonic()

    url, served = server.launch(load_settings(workspace), ports=ports)

    served.server_close()
    assert time.monotonic() - started < 5
    assert browser_opened == [url]


def test_creating_the_shortcut_again_replaces_it_rather_than_adding_a_second(workspace, desktop, tmp_path):
    from give_me_jobs.board import shortcut
    shortcut.create(workspace, desktop)
    (desktop / "notes.txt").write_text("the Candidate's own file\n", encoding="utf-8")
    kept = tmp_path / "the checkout kept"
    kept.mkdir()

    shortcut.create(kept, desktop)  # setup run again, from the folder the Candidate kept

    assert sorted(p.name for p in desktop.iterdir()) == ["give-me-jobs.lnk", "notes.txt"]
    assert Path(read_shortcut(desktop / "give-me-jobs.lnk")["folder"]) == kept


# ------------------------------------------------- a board that can't start, started where nobody sees a terminal
BROKEN = "search: [this list never closes\n"  # shared defaults the board can't read


@pytest.mark.slow
def test_a_board_that_cant_start_says_why_in_plain_words_and_logs_the_details(workspace):
    from helpers import gmj
    (workspace / "config" / "settings.yaml").write_text(BROKEN, encoding="utf-8")

    started = gmj("ui")

    said = started.stdout + started.stderr
    assert started.returncode == 1
    assert said.strip().startswith("The Job board couldn't start") and "Traceback" not in said
    log = (workspace / "data" / "logs" / "board.log").read_text(encoding="utf-8")
    assert "Traceback" in log and "settings.yaml" in log  # the details, for whoever helps the Candidate
    assert str(Path("data") / "logs" / "board.log") in said


def test_started_without_a_console_a_board_that_cant_start_says_why_in_a_message(workspace, monkeypatch):
    from give_me_jobs.board import shortcut
    from helpers import gmj_in_process
    shown = []
    monkeypatch.setattr(shortcut, "message_box", shown.append)  # Windows' own message box, not shown in a test
    monkeypatch.setattr(sys, "executable", str(Path(sys.executable).with_name("pythonw.exe")))  # the shortcut's
    (workspace / "config" / "settings.yaml").write_text(BROKEN, encoding="utf-8")

    started = gmj_in_process("ui")

    assert started.exit_code == 1
    [message] = shown
    assert message.startswith("The Job board couldn't start") and "Traceback" not in message
    assert "board.log" in message
