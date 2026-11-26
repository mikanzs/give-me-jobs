"""What the board shows, computed from the tracker: the columns before and after submitting, each Job's card, and
the header. Everything here is in the glossary's words; internal ids and codes never leave this module except as
opaque card keys."""
from __future__ import annotations

import hashlib
import re
from datetime import date, datetime

from .. import cover_letter, wording
from ..ats_match import ats_of
from ..explanation import BANDS, fit_of
from . import ats as board_ats

COLUMNS = [  # (key, name, side): the key is the page's handle on a column, the name what the Candidate reads
    ("qualified", "Qualified", "before"), ("review", "Review", "before"), ("ready", "Ready", "before"),
    ("needs_you", "Needs you", "before"),
    ("unconfirmed", "Unconfirmed", "after"), ("submitted", "Submitted", "after"), ("in_process", "In process", "after"),
    ("offer", "Offer", "after"), ("closed", "Closed", "after"),
]


HIDDEN = "hidden"  # low-fit, filtered-out and not yet scored Jobs: behind the toggle, not in a column
BEFORE_STAGES = {"qualified": "qualified", "review": "review", "blocked": "needs_you", "manual": "needs_you",
                 "closed": "closed", "low_fit": HIDDEN, "filtered_out": HIDDEN, "new": HIDDEN}
RESPONSES = {"In Review": "in_process", "Assessment": "in_process", "Interview": "in_process",
             "Info Requested": "in_process", "Offer": "offer", "Rejected": "closed", "Withdrawn": "closed"}


def card_key(uid: str) -> str:
    """A Job's opaque key on the board: stable, and never its id."""
    return hashlib.sha256(f"board card {uid}".encode()).hexdigest()[:16]


def draft_letter(row) -> bool:
    """Whether the Job's Cover letter is a draft waiting for the Candidate's approval."""
    return cover_letter.state(row) == cover_letter.DRAFT


def column(row, application) -> str:
    """The column a Job is in (or HIDDEN), from its stage and, once sent, its Application. A Response the employer
    sent outranks how the submission was recorded; otherwise only a confirmed submission is Submitted. Before
    submitting, a Job whose Cover letter is a draft waits in Needs you for the Candidate's approval, whatever its
    stage."""
    if row["stage"] == "applied":
        status = application["current_status"] if application else None
        if status in RESPONSES:
            return RESPONSES[status]
        return "submitted" if application and application["submission_status"] == "Submitted" else "unconfirmed"
    if row["stage"] == "prepared":
        return "needs_you" if draft_letter(row) else "ready"
    where = BEFORE_STAGES.get(row["stage"], HIDDEN)
    return "needs_you" if where in ("qualified", "review") and draft_letter(row) else where


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def needs(row, questions: int) -> str:
    """What a Job in Needs you needs from the Candidate."""
    notes = row["notes"] or ""
    if row["stage"] == "manual":
        return "Apply on the employer's site with your own account"
    if row["stage"] == "prepared" or (row["stage"] in ("qualified", "review") and draft_letter(row)):
        return "Approve the Cover letter"
    if questions:
        return f"Answer {_plural(questions, 'Pending question')}"
    if notes.startswith("CV manual review"):
        return "Review the CV for this Job"
    if notes.startswith("cover letter required"):
        return "The form requires a Cover letter, and none could be written"
    return "Approve the Cover letter" if draft_letter(row) else "Needs your review"


NOT_INTERESTED = "not interested"  # why a Job the Candidate dismissed is Closed (stored as its notes)
ENDED = {"Rejected": "Rejected", "Withdrawn": "Withdrawn by you"}


def ended(row, application) -> str:
    """Why a Closed Job ended."""
    status = application["current_status"] if application else None
    if row["stage"] == "applied" and status in ENDED:
        return ENDED[status]
    if (row["notes"] or "").strip() == NOT_INTERESTED:
        return "Not interested"
    return "The posting was taken down"


STALE = re.compile(r"stale: published (\d+) days ago")
TITLE = re.compile(r"title contains '([^']+)'")


def dropped(row, settings) -> str:
    """Why a Job sits behind the toggle: not scored yet, low fit, or filtered out (in the order evaluation checks)."""
    notes = row["notes"] or ""
    if row["stage"] == "new":
        return "Not scored yet"
    if row["stage"] == "low_fit":
        return f"Low fit: its Fit score is below {settings.thresholds.review}, the lowest the Review queue takes"
    stale = STALE.match(notes)
    if stale:
        return (f"Filtered out: the posting was {stale.group(1)} days old "
                f"(your limit is {settings.get('search.max_age_days', 14)} days)")
    if row["role_tier"] in ("excluded", "none"):
        title = TITLE.match(notes)
        return "Filtered out: not a role you're searching for" + (
            f" (the title contains '{title.group(1)}')" if title else "")
    if row["eligibility"] == "INELIGIBLE":
        return f"Filtered out: {wording.eligibility_evidence(row['eligibility'], row['eligibility_evidence'])}"
    return "Filtered out"


BEFORE = {"qualified", "review", "ready", "needs_you"}
SENT = {"unconfirmed", "submitted", "in_process", "offer", "closed"}
STAGE_COLUMNS = {"qualified": {"qualified"}, "review": {"review"}, "prepared": {"ready", "needs_you"},
                 "blocked": {"needs_you"}, "manual": {"needs_you"}, "applied": SENT, "closed": {"closed"},
                 "low_fit": {HIDDEN}, "filtered_out": {HIDDEN}, "new": {HIDDEN}}
STATUS_COLUMNS = sorted({"Applied": {"submitted", "unconfirmed"}, "Unconfirmed": {"unconfirmed"},
                         **{status: {where} for status, where in RESPONSES.items()}}.items(),
                        key=lambda status_columns: -len(status_columns[0]))  # the longest status name matches first
EVENT_COLUMNS = {  # the columns a Job can be in right after an event of this kind (missing: it moves nothing)
    "discovered": {HIDDEN},
    "prepared": BEFORE,  # tailoring moves nothing by itself, but a Run may make the Job Ready at once
    "apply_prepared": {"ready", "needs_you"}, "apply_blocked": {"needs_you"}, "apply_manual": {"needs_you"},
    "apply_submitted": {"submitted"}, "apply_pending_verification": {"unconfirmed"},
    "submitted": {"submitted"}, "closed": {"closed"}, "unblocked": {"qualified"},
    "letter_held": {"needs_you"}, "letter_approved": BEFORE, "letter_dropped": BEFORE,  # Cover letter approval
    "letter_rewritten": {"needs_you"}, "letter_unblocked": {"needs_you"},  # a draft waits for the Candidate
}


def _could_be_in(event) -> set[str] | None:
    """The columns a Job can be in right after this timeline event; None when the event moves nothing."""
    detail = event["detail"] or ""
    if event["kind"] == "evaluated":  # "<stage> score=..."
        return STAGE_COLUMNS.get(detail.split(" ", 1)[0])
    if event["kind"] == "status":  # "<status> <note>"
        return next((c for s, c in STATUS_COLUMNS if detail == s or detail.startswith(s + " ")), None)
    return EVENT_COLUMNS.get(event["kind"])


def entered(events: list, where: str) -> datetime | None:
    """When the Job entered the column it is in, from its timeline (oldest first): the earliest of the latest
    events that each leave it able to be there. None when no event tells."""
    since = None
    for event in reversed(events):
        could = _could_be_in(event)
        if could is None:
            continue
        if where not in could:
            break
        since = event["at"]
    return datetime.fromisoformat(since) if since else None


def _span(seconds: float) -> str:
    hours, days = int(seconds // 3600), int(seconds // 86400)
    if hours < 1:
        return "less than an hour"
    if days < 1:
        return _plural(hours, "hour")
    return _plural(days, "day") if days < 14 else _plural(days // 7, "week")


def _days_ago(days: int) -> str:
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    return f"{_plural(days, 'day')} ago" if days < 14 else f"{_plural(days // 7, 'week')} ago"


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _day(d: date) -> str:
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def _iso_day(text: str | None) -> date | None:
    try:
        return date.fromisoformat((text or "")[:10])
    except ValueError:
        return None


def follow_up(on: date, today: date) -> dict:
    """When to follow up on an Application with no Response yet, and whether it is due."""
    if on > today:
        return {"text": f"Follow up on {_day(on)}", "due": False}
    return {"text": "Follow up today" if on == today else f"Follow-up due since {_day(on)}", "due": True}


RESPONSE_WORDS = {"In Review": "In review", "Assessment": "Assessment", "Interview": "Interview",
                  "Info Requested": "Information requested"}


def _times(card: dict, where: str, events: list, application, now: datetime) -> None:
    """The card's times: how long it has been in its column, and once sent, how long ago and when to follow up."""
    since = entered(events, where)
    if since is not None:
        card["in_column"] = f"In this column for {_span(max((now - since).total_seconds(), 0))}"
    sent = _iso_day(application["application_date"]) if application and where in SENT else None
    if sent is not None:
        ago = _days_ago((now.date() - sent).days)
        card["sent"] = f"Sent {ago}, not confirmed" if where == "unconfirmed" else f"Submitted {ago}"
    due = _iso_day(application["follow_up_date"]) if application else None
    if due is not None and where in ("submitted", "unconfirmed"):
        card["follow_up"] = follow_up(due, now.date())
    if where == "in_process":
        card["response"] = RESPONSE_WORDS[application["current_status"]]


def _moment(at: datetime, now: datetime) -> str:
    days = (now.date() - at.date()).days
    day = "today" if days == 0 else "yesterday" if days == 1 else _day(at.date())
    return f"{day} at {at:%H:%M}"


def header(run: dict | None, now: datetime) -> dict:
    """The header: when the latest Run started, its Apply mode, whether it is in progress, finished or failed, and
    once over, when it ended (None before the first Run)."""
    if run is None:
        return {"run": None}
    shown = {"when": _moment(datetime.fromisoformat(run["started_at"]), now),
             "mode": wording.apply_mode(run["apply_mode"]), "status": wording.run_status(run["status"])}
    if run["ended_at"]:
        shown["ended"] = _moment(datetime.fromisoformat(run["ended_at"]), now)
    return {"run": shown}


def board(tracker, settings, now: datetime) -> dict:
    """The whole board: its columns with their cards, the Jobs behind the toggle, and the header."""
    applications = {a["job_uid"]: a for a in tracker.applications()}
    questions = dict(tracker.conn.execute(
        "SELECT job_uid, COUNT(*) FROM pending_questions WHERE answer IS NULL GROUP BY job_uid").fetchall())
    timelines: dict[str, list] = {}
    for event in tracker.conn.execute("SELECT job_uid, at, kind, detail FROM events ORDER BY id"):
        timelines.setdefault(event["job_uid"], []).append(event)
    columns = {key: [] for key, _, _ in [*COLUMNS, (HIDDEN, None, None)]}
    for row in tracker.jobs():
        application = applications.get(row["uid"])
        where = column(row, application)
        card = _card(row, settings)
        if where == "needs_you":
            card["reason"] = needs(row, questions.get(row["uid"], 0))
        elif where == "closed":
            card["reason"] = ended(row, application)
        elif where == HIDDEN:
            card["reason"] = dropped(row, settings)
        if where != HIDDEN:
            _times(card, where, timelines.get(row["uid"], []), application, now)
        columns[where].append(card)
    return {"header": header(tracker.latest_run(), now),
            "columns": [{"key": key, "name": name, "side": side, "cards": columns[key]} for key, name, side in COLUMNS],
            "hidden": {"name": "Low fit and filtered out", "cards": columns[HIDDEN]}}


def _card(row, settings) -> dict:
    """A Job's card: company and title; its Fit score with its word, with the top strengths and lacking items of
    its explanation; and its ATS match, only once one has been calculated."""
    card = {"key": card_key(row["uid"]), "company": row["company"], "title": row["title"]}
    fit = fit_of(row, settings.thresholds)
    if fit:
        card["fit"] = {"score": fit["total"], "word": BANDS[fit["band"]]}
        card["strengths"] = [s["text"] for s in fit["strengths"]]
        card["lacking"] = [x["text"] for x in fit["lacking"]]
    ats = board_ats.summary(ats_of(row))  # job-board 13
    if ats:
        card["ats"] = ats
    return card
