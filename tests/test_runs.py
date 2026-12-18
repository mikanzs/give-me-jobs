"""Runs are recorded: every Run keeps its start, end, Apply mode, status and counts, and every Job remembers the Run
that first found it. Seam 1: the agent core against a throwaway workspace with the fictional example candidate."""
import shutil
import sqlite3
import sys
from datetime import datetime, timedelta

import pytest

from give_me_jobs import processes, runs, sources
from give_me_jobs.db import Tracker

from helpers import FakeBoards, another_run, gmj_in_process, jobs_file, reloaded, watch_only

ACME, GRINGO, TRAPPY = 0, 3, 9  # sample jobs: qualified, filtered out (US only), review (AI-directed instructions)
ACME_COPY = 1  # Acme AI's posting again, from a job site
ACME_BOARD = "https://api.lever.co/v0/postings/acmeai"


def _board(workspace):
    """The tracker as the board reads it: its own connection to the workspace's tracker."""
    return Tracker(workspace / "data" / "tracker.db")


class WatchedBoards(FakeBoards):
    """Acme AI's board, listing no postings, noting the latest Run as the board sees it each time it is read."""

    def __init__(self, workspace):
        super().__init__({ACME_BOARD: []})
        self.workspace, self.runs_seen = workspace, []

    def get_json(self, url, params=None):
        self.runs_seen.append(_board(self.workspace).latest_run())
        return super().get_json(url, params)


def _live(workspace, monkeypatch, **preferences):
    """The agent watching only Acme AI's board, which notes the Run in progress while it is searched."""
    watch_only(workspace, [{"name": "Acme AI", "ats": "lever", "token": "acmeai"}], llm={"provider": "none"},
               **preferences)
    boards = WatchedBoards(workspace)
    monkeypatch.setattr(sources, "HTTP", lambda: boards)
    return reloaded(workspace), boards


def test_an_offline_run_is_recorded_as_finished_with_its_apply_mode_and_counts(app, tmp_path):
    runs.daily(app, from_file=jobs_file(tmp_path, ACME, GRINGO, TRAPPY))

    run = app.tracker.latest_run()
    assert run["status"] == "finished"
    assert run["apply_mode"] == "dry_run"
    assert run["started_at"] and run["ended_at"] and run["started_at"] <= run["ended_at"]
    assert run["counts"] == {"found": 3, "new": 3, "known": 0, "duplicate": 0,
                             "evaluated": 3, "qualified": 1, "review": 1, "low_fit": 0, "filtered": 1,
                             "rescored": 0, "ats_match_redone": 0, "ats_match_waiting": 0, "rechecked": 0, "expired": 0,
                             "outcomes": {"prepared": 1}}


def test_a_live_run_is_in_progress_while_it_searches_and_finished_afterwards(workspace, monkeypatch):
    app, boards = _live(workspace, monkeypatch, apply={"mode": "assisted"})

    runs.daily(app)

    during = boards.runs_seen[0]
    assert (during["status"], during["apply_mode"], during["ended_at"]) == ("in_progress", "assisted", None)
    after = _board(workspace).latest_run()
    assert (after["id"], after["status"]) == (during["id"], "finished")
    assert after["counts"]["found"] == 0


def test_a_run_that_crashes_is_marked_failed_with_why_and_what_it_counted(app, workspace, tmp_path):
    (workspace / "data" / "applications_tracker.xlsx").mkdir()  # the export can't be written, as when it is open

    with pytest.raises(OSError):
        runs.daily(app, from_file=jobs_file(tmp_path, GRINGO, TRAPPY))

    run = _board(workspace).latest_run()
    assert run["status"] == "failed" and run["ended_at"]
    assert "applications_tracker.xlsx" in run["detail"]
    assert (run["counts"]["found"], run["counts"]["new"], run["counts"]["review"]) == (2, 2, 1)


def test_each_job_keeps_the_run_that_first_found_it(app, tmp_path):
    first = runs.daily(app, from_file=jobs_file(tmp_path, ACME))["run"]
    second = runs.daily(app, from_file=jobs_file(tmp_path, ACME, ACME_COPY, GRINGO))["run"]

    found_in = {r["company"]: r["found_in_run"] for r in app.tracker.jobs()}
    assert found_in == {"Acme AI": first, "Gringo Corp": second}  # seen again, and as a copy: still the first Run
    counted = app.tracker.latest_run()["counts"]
    assert [counted[k] for k in ("found", "new", "known", "duplicate")] == [3, 1, 1, 1]


def test_runs_are_listed_newest_first(app, tmp_path):
    first = runs.daily(app, from_file=jobs_file(tmp_path, GRINGO))["run"]
    second = runs.daily(app, from_file=jobs_file(tmp_path, TRAPPY))["run"]
    unreadable = tmp_path / "unreadable.json"
    unreadable.write_text("[{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        runs.daily(app, from_file=unreadable)

    listed = [(r["id"], r["status"]) for r in app.tracker.runs()]

    assert listed[1:] == [(second, "finished"), (first, "finished")]
    assert listed[0][1] == "failed" and listed[0][0] == app.tracker.latest_run()["id"]


def test_a_scheduled_run_in_assisted_mode_records_the_dry_run_it_used_and_why(workspace, monkeypatch):
    app, boards = _live(workspace, monkeypatch, apply={"mode": "assisted"})

    runs.daily(app, scheduled=True)

    assert boards.runs_seen[0]["apply_mode"] == "dry_run"  # from the start
    run = app.tracker.latest_run()
    assert (run["status"], run["apply_mode"]) == ("finished", "dry_run")
    assert "apply mode is assisted, which needs you at the screen" in run["detail"]


def test_a_run_refused_for_onboarding_is_recorded_as_finished_with_why(workspace, tmp_path):
    shutil.rmtree(workspace / "profile")  # a new Candidate: no Fact bank yet
    app = reloaded(workspace)

    this_run = runs.daily(app, from_file=jobs_file(tmp_path, ACME, GRINGO))

    run = app.tracker.latest_run()
    assert run["status"] == "finished" and "onboarding needed" in run["detail"]
    assert (run["counts"]["found"], run["counts"]["new"], run["counts"]["evaluated"]) == (2, 2, 0)
    assert {r["found_in_run"] for r in app.tracker.jobs()} == {this_run["run"]}  # found, kept new for later


TRACKER_BEFORE_RUNS = """CREATE TABLE jobs (
  uid TEXT PRIMARY KEY, source TEXT, external_id TEXT, company TEXT, title TEXT,
  url TEXT, apply_url TEXT, location TEXT, workplace TEXT, published_at TEXT,
  discovered_at TEXT, ats TEXT, description TEXT, tags TEXT, salary TEXT,
  dedupe_key TEXT, stage TEXT DEFAULT 'new', eligibility TEXT, eligibility_evidence TEXT, role_tier TEXT,
  fit_score INTEGER, fit_breakdown TEXT, fit_reasons TEXT, fit_method TEXT, fit_explanation TEXT, ats_explanation TEXT,
  cv_assessment TEXT, cv_report TEXT, cv_version TEXT, cover_letter TEXT, flags TEXT,
  is_active INTEGER DEFAULT 1, active_checked_at TEXT, notes TEXT
)"""  # the jobs table as trackers created before Runs were recorded have it (and no runs table)


def test_a_tracker_from_before_runs_keeps_its_jobs_and_records_runs_from_now_on(workspace, tmp_path):
    db = sqlite3.connect(workspace / "data" / "tracker.db")
    db.execute(TRACKER_BEFORE_RUNS)
    db.execute("INSERT INTO jobs (uid, source, company, title, url, stage, discovered_at, flags) VALUES (?,?,?,?,?,?,?,?)",
               ("0ldj0b0000000001", "greenhouse", "Earlier Co", "Senior Product Manager", "https://example.com/1",
                "review", "2026-11-01", "[]"))
    db.commit()
    db.close()
    app = reloaded(workspace)
    assert app.tracker.runs() == [] and app.tracker.latest_run() is None

    this_run = runs.daily(app, from_file=jobs_file(tmp_path, GRINGO))

    found_in = {r["company"]: r["found_in_run"] for r in app.tracker.jobs()}
    assert found_in == {"Earlier Co": None, "Gringo Corp": this_run["run"]}  # found before Runs were recorded
    assert [r["status"] for r in app.tracker.runs()] == ["finished"]


def test_a_run_is_refused_while_another_is_in_progress_saying_when_that_one_started(app, workspace, tmp_path):
    with another_run(workspace):
        running = app.tracker.latest_run()

        with pytest.raises(runs.RunInProgress) as refused:
            runs.daily(app, from_file=jobs_file(tmp_path, ACME))

        started = datetime.fromisoformat(running["started_at"])
        assert str(refused.value) == (f"A Run is already in progress: it started today at {started:%H:%M}. "
                                      "Wait for it to end, then start another.")
        assert [(r["id"], r["status"]) for r in app.tracker.runs()] == [(running["id"], "in_progress")]
        assert app.tracker.jobs() == []  # the refused Run did nothing


def test_a_run_whose_program_was_killed_is_interrupted_and_never_blocks_the_next(app, workspace, tmp_path):
    with another_run(workspace) as program:
        cut_off = app.tracker.latest_run()["id"]
        program.kill()
        program.wait()

    assert (app.tracker.latest_run()["id"], app.tracker.latest_run()["status"]) == (cut_off, "interrupted")
    this_run = runs.daily(app, from_file=jobs_file(tmp_path, ACME))

    assert [(r["id"], r["status"]) for r in app.tracker.runs()] == [(this_run["run"], "finished"),
                                                                     (cut_off, "interrupted")]


def test_gmj_run_daily_says_a_run_is_in_progress_and_exits_non_zero(app, workspace, tmp_path):
    with another_run(workspace):
        started = datetime.fromisoformat(app.tracker.latest_run()["started_at"])

        result = gmj_in_process("run-daily", "--from-file", str(jobs_file(tmp_path, ACME)))

    assert result.exit_code == 1
    assert f"A Run is already in progress: it started today at {started:%H:%M}." in result.output
    assert app.tracker.jobs() == []


@pytest.mark.skipif(sys.platform == "darwin", reason="the creation time is read on Windows and Linux only")
def test_a_program_that_got_the_process_id_of_a_runs_gone_program_is_not_that_run():
    started = datetime.now()

    assert processes.alive(processes.os.getpid(), since=started)  # this program, started before
    assert not processes.alive(processes.os.getpid(), since=started - timedelta(days=1))  # created after: another
