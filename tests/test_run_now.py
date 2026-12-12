"""Run now (board-design 02): the board's header says how the latest Run is going or how it ended, in this computer's
local time, and its "Run now" button starts a Run, one at a time, whoever started the other.
Seam 2: the board's JSON interface, in-process, against a throwaway workspace with the fictional example candidate;
the Run's launcher is faked (no real Run starts)."""
from datetime import date, datetime, time, timedelta

import pytest

from give_me_jobs import db

from helpers import another_run, day_words


def _at(monkeypatch, day: date, hh_mm: str) -> None:
    """What the tracker records from now on happens on `day` at `hh_mm`, this computer's local time."""
    monkeypatch.setattr(db, "now_iso", lambda: f"{day.isoformat()}T{hh_mm}:00")


def _clock(board, day: date, hh_mm: str) -> None:
    """The board reads the time as `day` at `hh_mm`."""
    board.server.clock = lambda: datetime.combine(day, time.fromisoformat(hh_mm))


def _apply_mode(workspace, board, mode: str) -> None:
    """The Candidate's Apply mode is now `mode`, and the board has read it."""
    (workspace / "config" / "settings.local.yaml").write_text(f"apply:\n  mode: {mode}\n", encoding="utf-8")
    board.server.reload()


def _run(board) -> dict:
    return board.board()["header"]["run"]


def test_before_the_first_run_the_header_says_so(board):
    assert board.board()["header"]["run"] is None


def test_a_finished_run_says_when_it_started_and_ended_in_local_time_and_its_apply_mode(app, board, monkeypatch):
    today = date.today()
    _at(monkeypatch, today, "09:00")
    run = app.tracker.start_run("dry_run")
    _at(monkeypatch, today, "09:12")
    app.tracker.end_run(run, "finished", {})
    _clock(board, today, "10:30")

    assert _run(board) == {"state": "finished", "said": "Last Run today at 09:00, finished at 09:12 · Dry run"}
    _clock(board, today + timedelta(days=1), "08:00")
    assert _run(board)["said"] == "Last Run yesterday at 09:00, finished at 09:12 · Dry run"
    _clock(board, today + timedelta(days=5), "08:00")
    assert _run(board)["said"] == f"Last Run {day_words(today)} at 09:00, finished at 09:12 · Dry run"


def test_a_run_ending_the_next_day_says_which_day_it_ended(app, board, monkeypatch):
    today = date.today()
    _at(monkeypatch, today - timedelta(days=1), "23:50")
    run = app.tracker.start_run("auto")
    _at(monkeypatch, today, "00:20")
    app.tracker.end_run(run, "finished", {})
    _clock(board, today, "10:30")

    assert _run(board)["said"] == "Last Run yesterday at 23:50, finished today at 00:20 · Auto"


def test_a_failed_run_says_so_with_why(app, board, monkeypatch):
    today = date.today()
    _at(monkeypatch, today, "09:00")
    run = app.tracker.start_run("assisted")
    _at(monkeypatch, today, "09:03")
    app.tracker.end_run(run, "failed", {}, "PermissionError: the export is open in another program")
    _clock(board, today, "10:30")

    assert _run(board) == {"state": "failed", "said": "Last Run today at 09:00, failed at 09:03 · Assisted",
                           "why": "PermissionError: the export is open in another program"}


def test_how_a_run_ended_is_said_in_words_never_as_its_code(app, board, monkeypatch):
    today = date.today()
    _at(monkeypatch, today, "09:00")
    run = app.tracker.start_run("dry_run")
    _at(monkeypatch, today, "09:05")
    app.tracker.end_run(run, "stopped_early", {})  # a status the board has no word of its own for
    _clock(board, today, "10:30")

    assert _run(board)["said"] == "Last Run today at 09:00, stopped early at 09:05 · Dry run"


def test_a_run_in_progress_says_since_when_and_in_which_apply_mode(workspace, board):
    with another_run(workspace, "dry_run"):
        started = datetime.fromisoformat(_latest(workspace)["started_at"])

        assert _run(board) == {"state": "running", "said": f"Running since {started:%H:%M} · Dry run"}
        board.later(days=1)
        assert _run(board)["said"] == f"Running since yesterday at {started:%H:%M} · Dry run"


def test_a_run_whose_program_was_cut_off_says_it_was_interrupted(workspace, board):
    with another_run(workspace, "auto") as program:
        started = datetime.fromisoformat(_latest(workspace)["started_at"])
        program.kill()
        program.wait()

    assert _run(board) == {"state": "interrupted", "said": f"Last Run today at {started:%H:%M}, interrupted · Auto"}


def _latest(workspace) -> dict:
    tracker = db.Tracker(workspace / "data" / "tracker.db")
    try:
        return tracker.latest_run()
    finally:
        tracker.close()


@pytest.mark.parametrize("mode, asked", [
    ("dry_run", None),
    ("assisted", "In Assisted mode the Run opens the browser and asks you before each submit."),
    ("auto", "In Auto mode the Run submits every application that passes all the guards, without asking you."),
])
def test_run_now_asks_first_in_assisted_and_auto_saying_what_the_mode_will_do(workspace, board, mode, asked):
    _apply_mode(workspace, board, mode)

    assert board.board()["header"]["start"] == {
        "mode": mode, "ask": asked and {"title": f"Start a Run in {mode.capitalize()} mode?", "said": asked}}


# ------------------------------------------------- Run now: POST /api/run
class FakeLauncher:
    """Starts no Run: notes each start the board asks for (the workspace's settings, the Apply mode)."""

    def __init__(self, fails: Exception | None = None):
        self.started, self.fails = [], fails

    def __call__(self, settings, mode: str) -> None:
        if self.fails:
            raise self.fails
        self.started.append((settings.root, mode))


@pytest.fixture
def launcher(board):
    fake = FakeLauncher()
    board.server.launcher = fake
    return fake


def test_run_now_starts_a_run_in_the_candidates_apply_mode_and_answers_at_once(workspace, board, launcher):
    _apply_mode(workspace, board, "assisted")

    answer = board.change("/api/run", {"mode": "assisted"})

    assert (answer.status_code, answer.json()) == (202, {"started": True})
    assert launcher.started == [(workspace, "assisted")]


def test_run_now_is_refused_while_a_run_is_in_progress_saying_when_it_started(workspace, board, launcher):
    with another_run(workspace, "dry_run"):
        started = datetime.fromisoformat(_latest(workspace)["started_at"])

        answer = board.change("/api/run", {"mode": "dry_run"})

    assert answer.status_code == 409
    assert answer.json() == {"error": f"A Run is already in progress: it started today at {started:%H:%M}. "
                                      "Wait for it to end, then start another."}
    assert launcher.started == []


def test_run_now_after_an_interrupted_run_starts_a_new_one(workspace, board, launcher):
    with another_run(workspace, "dry_run") as program:
        program.kill()
        program.wait()

    assert board.change("/api/run", {"mode": "dry_run"}).status_code == 202
    assert launcher.started == [(workspace, "dry_run")]


def test_run_now_needs_the_pages_token(board, launcher):
    answer = board.http.post("/api/run", json={"mode": "dry_run"}, headers={"Origin": board.server.url.rstrip("/")})

    assert answer.status_code == 403
    assert launcher.started == []


def test_run_now_is_refused_when_the_apply_mode_changed_since_the_page_asked(workspace, board, launcher):
    _apply_mode(workspace, board, "auto")

    answer = board.change("/api/run", {"mode": "dry_run"})  # the page showed Dry run, and asked nothing

    assert answer.status_code == 409
    assert answer.json() == {"error": "Your Apply mode is now Auto. Look at it again, then press Run now."}
    assert launcher.started == []


def test_a_run_that_cant_start_says_why(board):
    board.server.launcher = FakeLauncher(fails=FileNotFoundError(2, "No such file or directory", "python.exe"))

    answer = board.change("/api/run", {"mode": "dry_run"})

    assert answer.status_code == 500
    assert answer.json()["error"].startswith("The Run couldn't start: ")


def test_the_run_starts_as_gmj_run_daily_in_a_program_of_its_own_with_no_window(workspace, board, monkeypatch):
    """The board's own launcher, with starting programs faked: it starts no Run."""
    import subprocess
    import sys

    from give_me_jobs import processes
    started = []
    monkeypatch.setattr(processes.subprocess, "Popen", lambda command, **how: started.append((command, how)))
    _apply_mode(workspace, board, "assisted")

    assert board.change("/api/run", {"mode": "assisted"}).status_code == 202

    [(command, how)] = started
    assert command == [sys.executable, "-m", "give_me_jobs.cli", "run-daily", "--mode", "assisted"]  # not --scheduled
    assert how["env"]["GMJ_HOME"] == str(board.server.settings.root) and how["cwd"] == str(board.server.settings.root)
    assert how["stdin"] == subprocess.DEVNULL
    if sys.platform == "win32":  # no console window, and not stopped with the board (nor by Ctrl+C in its terminal)
        assert how["creationflags"] & subprocess.CREATE_NO_WINDOW
        assert how["creationflags"] & subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        assert how["start_new_session"] is True
