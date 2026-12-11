"""The daily Run: discover → evaluate (and rescore what is stale) → prepare → apply → monitor → export → report.

Every Run is recorded in the tracker: its start, end, Apply mode, status (in progress, finished, failed or interrupted)
and counts. Each Job it finds first records it (see Tracker.upsert_job). Only one Run is in progress at a time,
whoever starts it (the schedule, a terminal or the board)."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from pathlib import Path

from . import db, reports, wording
from .export import export
from .scheduler import scheduled_apply_mode
from .sources import discover, load_fixture


class RunInProgress(Exception):
    """A Run refused because another one is in progress (`run`); the message says when that one started."""

    def __init__(self, run: dict, now: datetime):
        super().__init__(refusal(run, now))
        self.run = run


def refusal(run: dict, now: datetime) -> str:
    """Why a Run can't start while `run` is in progress, in plain words."""
    started = wording.moment(datetime.fromisoformat(run["started_at"]), now)
    return f"A Run is already in progress: it started {started}. Wait for it to end, then start another."


def daily(app, from_file: Path | None = None, mode: str | None = None, scheduled: bool = False) -> dict:
    """One Run. Offline (`from_file`, a JSON list of jobs) it prepares materials but never applies or monitors;
    `scheduled`, nobody is at the screen, so assisted works as dry run. A Run that crashes, or is stopped (Ctrl+C), is
    recorded as failed with why, and the error goes on; one whose program is cut off (killed, the computer turned off)
    reads as interrupted. While another Run is in progress it is refused (RunInProgress) and does nothing.

    Returns what the Run did: `run` (its id), each step's result, `results` (each Job it tried, with the outcome)
    and `report` (the daily report's path)."""
    mode = mode or app.s.get("apply.mode", "dry_run")
    mode, note = scheduled_apply_mode(mode) if scheduled else (mode, None)
    try:
        this_run: dict = {"run": app.tracker.start_run(mode), "results": []}
    except db.RunInProgress as running:
        raise RunInProgress(running.run, datetime.now()) from None
    try:
        _steps(app, from_file, mode, note, this_run)
    except BaseException as e:  # never left in progress
        app.tracker.end_run(this_run["run"], "failed", _counts(this_run), f"{type(e).__name__}: {e}")
        raise
    app.tracker.end_run(this_run["run"], "finished", _counts(this_run), _held_back(this_run))
    return this_run


def _steps(app, from_file: Path | None, mode: str, note: str | None, this_run: dict) -> None:
    jobs, this_run["sources"] = (load_fixture(from_file), {"file": "ok"}) if from_file else discover(app.s)
    this_run["fetched"] = len(jobs)
    this_run["ingest"] = app.ingest(jobs, this_run["run"])
    this_run["evaluate"] = app.evaluate()
    if this_run["evaluate"].get("status") != "onboarding_needed":  # refused: nothing to prepare or apply yet
        this_run["rescore"] = app.rescore()  # the Jobs scored from a Fact bank, answers or Preferences since changed
        this_run["apply_mode_note"] = note
        _apply(app, mode, from_file, this_run["results"])
        this_run["monitor"] = app.monitor() if not from_file else {}
    export(app)
    this_run["report"] = reports.daily(app, this_run)


def _apply(app, mode: str, from_file: Path | None, results: list) -> None:
    for j in app.apply_queue(mode):
        if mode == "auto" and app.tracker.applications_today() >= app.s.max_per_day:
            break
        try:
            prep = app.prepare(j["uid"], check_live=not bool(from_file)) if not j["cv_version"] else {"status": "prepared"}
            if prep["status"] != "prepared":
                results.append((j, prep))
                continue
            if from_file:
                app.tracker.update_job(j["uid"], stage="prepared", notes="materials ready (offline run: not applied)")
                results.append((j, {"status": "prepared", "detail": "offline run: materials ready, not applied"}))
            else:
                results.append((j, app.apply(j["uid"], mode=mode)))
        except Exception as e:
            results.append((j, {"status": "failed", "detail": f"{type(e).__name__}: {e}"}))


def _counts(this_run: dict) -> dict:
    """What the Run counted so far: Jobs found, new, already known and duplicates; how evaluation sorted the new
    ones; the scores worked out again; and how many Jobs ended in each outcome of preparing and applying."""
    ingest, ev, rescore = this_run.get("ingest") or {}, this_run.get("evaluate") or {}, this_run.get("rescore") or {}
    return {"found": this_run.get("fetched", 0),
            **{k: ingest.get(k, 0) for k in ("new", "known", "duplicate")},
            "evaluated": ev.get("evaluated", 0), "qualified": len(ev.get("qualified", [])),
            "review": len(ev.get("review", [])), "low_fit": ev.get("low_fit", 0), "filtered": ev.get("filtered", 0),
            "rescored": len(rescore.get("rescored", [])), "rechecked": len(rescore.get("rechecked", [])),
            "outcomes": dict(Counter(r["status"] for _, r in this_run["results"]))}


def _held_back(this_run: dict) -> str:
    """What kept a finished Run from going all the way: no Fact bank yet (onboarding needed), or the Apply mode it
    worked in instead of the Candidate's (a scheduled Run in assisted mode)."""
    return (this_run.get("evaluate") or {}).get("detail") or this_run.get("apply_mode_note") or ""
