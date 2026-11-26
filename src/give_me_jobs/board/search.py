"""The Latest search tab: every Job first found in a Run (the latest one by default), ranked by Fit score. Everything
here is in the glossary's words; internal ids and codes never leave this module except as opaque keys (a row's key
is its card's, so it opens the same card detail)."""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime

from .. import wording
from ..ats_match import ats_of
from ..explanation import BANDS, fit_of
from . import ats as board_ats
from .detail import SOURCES
from .model import _days_ago, _iso_day, _moment, card_key, dropped


def _age(published: str | None, now: datetime) -> str:
    """How long ago the posting was published."""
    day = _iso_day(published)
    return f"Posted {_days_ago((now.date() - day).days)}" if day else "Posting date not given"


def _row(row, settings, now: datetime) -> dict:
    """One Job as its row shows it: company, title and source; its Fit score with its word; its ATS match, only once
    one has been calculated; its Eligibility; and the posting's age."""
    out = {"key": card_key(row["uid"]), "company": row["company"], "title": row["title"],
           "source": SOURCES.get(row["source"], (row["source"] or "").replace("_", " ").title())}
    fit = fit_of(row, settings.thresholds)
    if fit:
        out["fit"] = {"score": fit["total"], "word": BANDS[fit["band"]]}
    ats = board_ats.summary(ats_of(row))  # job-board 13: as its card shows it
    if ats:
        out["ats"] = ats
    out["eligibility"] = wording.eligibility(row["eligibility"])
    out["age"] = _age(row["published_at"], now)
    return out


def _why(row, settings) -> str:
    """Why the Run filtered the Job out (the board's own reason, under a "Filtered out" heading here)."""
    why = dropped(row, settings).removeprefix("Filtered out: ")
    return "No reason was recorded" if why == "Filtered out" else why[:1].upper() + why[1:]


def run_key(run_id: int) -> str:
    """A Run's opaque key on the board: stable, and never its id."""
    return hashlib.sha256(f"board run {run_id}".encode()).hexdigest()[:16]


def _found(n: int) -> str:
    """How many Jobs a Run found first (its new Jobs)."""
    return f"{n} new Job{'' if n == 1 else 's'}" if n else "No new Jobs"


def _run(run: dict, found: int, now: datetime) -> dict:
    """A Run as the picker offers it: when it started, its Apply mode, how it ended, and how many Jobs it found
    first."""
    return {"key": run_key(run["id"]), "when": _moment(datetime.fromisoformat(run["started_at"]), now),
            "mode": wording.apply_mode(run["apply_mode"]), "status": wording.run_status(run["status"]),
            "found": _found(found)}


def _picked(recorded: list[dict], key: str | None) -> dict | None:
    """The Run with this key (None when there is none), or without a key the latest (None before the first)."""
    if key is None:
        return recorded[0] if recorded else None
    return next((run for run in recorded if hmac.compare_digest(run_key(run["id"]), key)), None)


def search(tracker, settings, now: datetime, key: str | None = None) -> dict | None:
    """The Jobs first found in a Run (the one with this key, or the latest): those it kept ranked by Fit score
    (highest first, the ones not scored yet last, ties in the order found), and those it filtered out apart, in the
    order found, each saying why. With every Run to pick from, newest first. None when no Run has this key."""
    recorded = tracker.runs()
    run = _picked(recorded, key)
    if key is not None and run is None:
        return None
    counted = dict(tracker.conn.execute(
        "SELECT found_in_run, COUNT(*) FROM jobs WHERE found_in_run IS NOT NULL GROUP BY found_in_run").fetchall())
    found = tracker.conn.execute("SELECT * FROM jobs WHERE found_in_run=? ORDER BY rowid",
                                 (run["id"] if run else None,)).fetchall()
    kept = [_row(row, settings, now) for row in found if row["stage"] != "filtered_out"]
    kept.sort(key=lambda r: -r["fit"]["score"] if "fit" in r else 1)
    filtered = [{**_row(row, settings, now), "reason": _why(row, settings)}
                for row in found if row["stage"] == "filtered_out"]
    return {"runs": [_run(r, counted.get(r["id"], 0), now) for r in recorded],
            "run": run_key(run["id"]) if run else None, "jobs": kept, "filtered": filtered}
