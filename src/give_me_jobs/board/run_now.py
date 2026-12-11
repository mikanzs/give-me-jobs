"""Run now (board-design 02): the board's button starts a Run, the same Run as `gmj run-daily` in a terminal (not a
scheduled one), in the Candidate's Apply mode, as a program of its own: no console window, and it goes on when the
board or its tab closes. The board answers at once; the header follows the Run through live refresh.

One Run at a time is enforced where every Run starts (`runs.daily`); the board also says so before starting one."""
from __future__ import annotations

import os
import sys

from .. import processes, runs, wording
from ..db import Tracker

LOG = ("logs", "run-now.log")  # in the data folder: what Runs started from the board printed


def command(mode: str) -> list[str]:
    """`gmj run-daily` in this Apply mode, run by the Python the board runs on."""
    return [sys.executable, "-m", "give_me_jobs.cli", "run-daily", "--mode", mode]


def launch(settings, mode: str) -> None:
    """Starts the Run as a program of its own, on this workspace, its output added to the Run now log."""
    env = {**os.environ, "GMJ_HOME": str(settings.root), "PYTHONIOENCODING": "utf-8"}
    processes.detached(command(mode), settings.root, env, settings.data_dir.joinpath(*LOG))


def start(server, body: dict) -> tuple[int, dict]:
    """"Run now" from the page, which says the Apply mode it showed (`mode`): the Run starts, unless the mode has
    changed since (the page asks again), or another Run is in progress (saying when it started)."""
    settings = server.reload()
    mode = settings.get("apply.mode", "dry_run")
    if body.get("mode") != mode:
        return 409, {"error": f"Your Apply mode is now {wording.apply_mode(mode)}. Look at it again, then press "
                              "Run now."}
    tracker = Tracker(settings.data_dir / "tracker.db")
    try:
        running = tracker.running_run()
    finally:
        tracker.close()
    if running is not None:
        return 409, {"error": runs.refusal(running, server.clock())}
    try:
        server.launcher(settings, mode)
    except OSError as e:
        return 500, {"error": f"The Run couldn't start: {e.strerror or e}. Try again, or close the board and open "
                              "it again."}
    return 202, {"started": True}
