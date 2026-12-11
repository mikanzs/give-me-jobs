"""How the agent starts the other programs it uses (the scheduler's tools, Claude Code, a Run from the board), and
tells whether a program it recorded is still running."""
from __future__ import annotations

import os
import subprocess
from datetime import datetime
from pathlib import Path

NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
"""On Windows, a program the agent starts opens no console window of its own, even when the board runs without one
(started from the desktop shortcut). Passed to `subprocess.run` and `subprocess.Popen`."""

SLACK_SECONDS = 2.0
"""A program recorded as started at a second may have been created up to then (times are kept to the second)."""


def detached(command: list[str], cwd: Path, env: dict, log: Path) -> subprocess.Popen:
    """Starts `command` as a program of its own: no console window, not stopped with the program that started it (nor
    by Ctrl+C in its terminal), its output appended to `log`."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("ab") as out:
        if os.name == "nt":
            apart = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
        else:
            apart = {"start_new_session": True}
        return subprocess.Popen(command, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT, close_fds=True, **apart)


def alive(pid: int | None, since: datetime) -> bool:
    """Whether the program with this process id, recorded as started at `since` (local time), is still running.

    Windows reuses process ids: a running program created after `since` is another one that got the id, so the
    recorded one is gone. Where the creation time can't be read (neither Windows nor Linux), a running program with
    the id counts as the recorded one."""
    if not pid or pid <= 0:
        return False
    created = _created(pid) if os.name == "nt" else _posix_created(pid)
    if created is None:
        return False
    return created is True or created <= since.timestamp() + SLACK_SECONDS


def _created(pid: int) -> float | bool | None:
    """Windows: when the running program with this id was created (seconds since the epoch); None when none runs."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:  # no such program (or one this user may not look at, which isn't a Run of theirs)
        return None
    try:
        code = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:  # STILL_ACTIVE
            return None
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
            return True
        ticks = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime  # 100 ns since 1601-01-01 (UTC)
        return ticks / 10_000_000 - 11_644_473_600
    finally:
        kernel.CloseHandle(handle)


def _posix_created(pid: int) -> float | bool | None:
    """Elsewhere: when the running program with this id was created, where Linux says; True when it runs but its
    creation time can't be read; None when none runs."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except PermissionError:  # another user's program: it runs
        pass
    except OSError:
        return None
    try:
        ticks = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
        booted = next(int(line.split()[1]) for line in Path("/proc/stat").read_text().splitlines()
                      if line.startswith("btime "))
        return booted + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return True
