"""What the board shows, computed from the tracker: the columns before and after submitting, each Job's card, and
the header. Everything here is in the glossary's words; internal ids and codes never leave this module except as
opaque card keys."""
from __future__ import annotations

import hashlib
from datetime import date, datetime

from .. import cover_letter, records, wording
from ..actions import EXPIRED, NOT_INTERESTED
from ..ats_match import ats_of
from ..explanation import BANDS, fit_of
from . import ats as board_ats
from . import chance
from . import location

COLUMNS = [  # (key, name, side): the key is the page's handle on a column, the name what the Candidate reads
    ("qualified", "Qualified", "before"), ("review", "Review", "before"), ("ready", "Ready", "before"),
    ("needs_you", "Needs you", "before"),
    ("unconfirmed", "Unconfirmed", "after"), ("submitted", "Submitted", "after"), ("in_process", "In process", "after"),
    ("offer", "Offer", "after"), ("closed", "Closed", "after"),
]


HIDDEN = "hidden"  # low-fit, filtered-out and not yet scored Jobs: behind the toggle, not in a column
BEFORE_STAGES = {"qualified": "qualified", "review": "review", "blocked": "needs_you", "manual": "needs_you",
                 "closed": "closed", "low_fit": HIDDEN, "filtered_out": HIDDEN, "new": HIDDEN}
RESPONSES = {**{status: "in_process" for status in wording.RESPONSES}, "Offer": "offer",
             **{status: "closed" for status in wording.ENDINGS}}  # a status since submitting -> its column


def card_key(uid: str) -> str:
    """A Job's opaque key on the board: stable, and never its id."""
    return hashlib.sha256(f"board card {uid}".encode()).hexdigest()[:16]


def card(tracker, key: str):
    """The tracked Job whose card has this key, or None (see GONE)."""
    uid = next((uid for uid in tracker.uids() if card_key(uid) == key), None)  # uids only: rows carry postings
    return tracker.job(uid) if uid else None


GONE = "This Job isn't on the board any more. Reload the board."  # what the board says when `card` finds none
UNREADABLE = "The board couldn't read this change. Reload the board and try again."  # a change it can't read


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


def _needs(row, questions: int) -> tuple[str, str]:
    """What a Job in Needs you needs from the Candidate: in a sentence, and in a word or two (its status)."""
    notes = row["notes"] or ""
    if row["stage"] == "manual":
        return "Apply on the employer's site with your own account", "Your account"
    if row["stage"] == "prepared" or (row["stage"] in ("qualified", "review") and draft_letter(row)):
        return "Approve the Cover letter", "Approve letter"
    if questions:
        return f"Answer {_plural(questions, 'Pending question')}", _plural(questions, "question")
    if notes.startswith(records.CV_REVIEW):
        return "Review the CV for this Job", "Review CV"
    if notes.startswith(records.COVER_LETTER_REQUIRED):
        return "The form requires a Cover letter, and none could be written", "Letter needed"
    return ("Approve the Cover letter", "Approve letter") if draft_letter(row) else ("Needs your review", "Your review")


def needs(row, questions: int) -> str:
    """What a Job in Needs you needs from the Candidate."""
    return _needs(row, questions)[0]


def ended(row, application) -> str:
    """Why a Closed Job ended."""
    status = application["current_status"] if application else None
    if row["stage"] == "applied" and status in wording.ENDINGS:
        return wording.status(status)
    if (row["notes"] or "").strip() == NOT_INTERESTED:
        return "Not interested"
    if (row["notes"] or "").strip() == EXPIRED:
        return "Expired"
    return "The posting was taken down"


def dropped(row, settings) -> str:
    """Why a Job sits behind the toggle: not scored yet, low fit, or filtered out (in the order evaluation checks)."""
    notes = row["notes"] or ""
    if row["stage"] == "new":
        return "Not scored yet"
    if row["stage"] == "low_fit":
        return f"Low fit: its Fit score is below {settings.thresholds.review}, the lowest the Review queue takes"
    stale = records.STALE.read(notes)
    if stale:
        return (f"Filtered out: the posting was {stale['days']} days old "
                f"(your limit is {settings.max_age_days} days)")
    if row["role_tier"] in ("excluded", "none"):
        title = records.TITLE_EXCLUDED.read(notes)
        return "Filtered out: not a role you're searching for" + (
            f" (the title contains '{title['words']}')" if title else "")
    if row["eligibility"] == "INELIGIBLE":
        return f"Filtered out: {wording.eligibility_evidence(row)}"
    return "Filtered out"


BEFORE = {"qualified", "review", "ready", "needs_you"}
SENT = {"unconfirmed", "submitted", "in_process", "offer", "closed"}
STAGE_COLUMNS = {"qualified": {"qualified"}, "review": {"review"}, "prepared": {"ready", "needs_you"},
                 "blocked": {"needs_you"}, "manual": {"needs_you"}, "applied": SENT, "closed": {"closed"},
                 "low_fit": {HIDDEN}, "filtered_out": {HIDDEN}, "new": {HIDDEN}}
STATUS_COLUMNS = {"Applied": {"submitted", "unconfirmed"}, "Unconfirmed": {"unconfirmed"},
                  **{status: {where} for status, where in RESPONSES.items()}}
EVENT_COLUMNS = {  # the columns a Job can be in right after an event of this kind (missing: it moves nothing)
    "discovered": {HIDDEN},
    "prepared": BEFORE,  # tailoring moves nothing by itself, but a Run may make the Job Ready at once
    "apply_prepared": {"ready", "needs_you"}, "apply_blocked": {"needs_you"}, "apply_manual": {"needs_you"},
    "apply_submitted": {"submitted"}, "apply_pending_verification": {"unconfirmed"},
    "submitted": {"submitted"}, "closed": {"closed"}, "unblocked": {"qualified"},
    "letter_held": {"needs_you"}, "letter_approved": BEFORE, "letter_dropped": BEFORE,  # Cover letter approval
    "letter_rewritten": {"needs_you"}, "letter_unblocked": {"needs_you"},  # a draft waits for the Candidate
}


def could_be_in(event) -> set[str] | None:
    """The columns a Job can be in right after this timeline event; None when the event moves nothing."""
    detail = event["detail"] or ""
    if event["kind"] == "evaluated":
        scored = records.EVALUATED.read(detail)
        return STAGE_COLUMNS.get(scored["stage"]) if scored else None
    if event["kind"] == "status":
        status = records.read_status_event(detail, STATUS_COLUMNS)
        return STATUS_COLUMNS[status[0]] if status else None
    if event["kind"] in ("moved_by_you", "put_back"):  # board-moves 04: the detail is the stage it went to
        return STAGE_COLUMNS.get(detail.strip())
    return EVENT_COLUMNS.get(event["kind"])


def entered(events: list, where: str) -> datetime | None:
    """When the Job entered the column it is in, from its timeline (oldest first): the earliest of the latest
    events that each leave it able to be there. None when no event tells."""
    since = None
    for event in reversed(events):
        could = could_be_in(event)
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


MONTHS, day = wording.MONTHS, wording.day  # a day as the board says it everywhere ("12 Nov 2026")


def _iso_day(text: str | None) -> date | None:
    try:
        return date.fromisoformat((text or "")[:10])
    except ValueError:
        return None


def posted(published: str | None, now: datetime) -> dict:
    """When the source published the posting and how long ago, as two parts the page shows apart ({"date": "Posted
    12 Nov 2026", "age": "3 weeks ago"}), or {"date": "Posting date not given"}. Cards and Latest search rows say it
    in these words (card-glance 03)."""
    on = _iso_day(published)
    if on is None:
        return {"date": "Posting date not given"}
    return {"date": f"Posted {day(on)}", "age": _days_ago((now.date() - on).days)}


def follow_up(on: date, today: date) -> dict:
    """When to follow up on an Application with no Response yet, and whether it is due."""
    if on > today:
        return {"text": f"Follow up on {day(on)}", "due": False}
    return {"text": "Follow up today" if on == today else f"Follow-up due since {day(on)}", "due": True}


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
        card["response"] = wording.status(application["current_status"])


_moment = wording.moment  # "today at 09:12"


ASKS = {  # what "Run now" asks before a Run in this Apply mode starts (a Dry run starts at once)
    "assisted": "In Assisted mode the Run opens the browser and asks you before each submit.",
    "auto": "In Auto mode the Run submits every application that passes all the guards, without asking you.",
}


def _ask(apply_mode: str) -> dict | None:
    said = ASKS.get(apply_mode)
    return {"title": f"Start a Run in {wording.apply_mode(apply_mode)} mode?", "said": said} if said else None


def _ended(started: datetime, ended: datetime, now: datetime) -> str:
    """When a Run ended: the time alone on the day it started, else the moment ("today at 00:20")."""
    return f"at {ended:%H:%M}" if ended.date() == started.date() else _moment(ended, now)


def header(run: dict | None, now: datetime, apply_mode: str = "dry_run") -> dict:
    """The header: how the latest Run is going or how it ended, in this computer's local time (None before the
    first), and what "Run now" would start: a Run in the Candidate's Apply mode, with what to ask first."""
    start = {"mode": apply_mode, "ask": _ask(apply_mode)}
    if run is None:
        return {"run": None, "start": start}
    mode = wording.apply_mode(run["apply_mode"])
    started = datetime.fromisoformat(run["started_at"])
    if run["status"] == "in_progress":
        since = f"{started:%H:%M}" if started.date() == now.date() else _moment(started, now)
        return {"run": {"state": "running", "said": f"Running since {since} · {mode}"}, "start": start}
    how = wording.run_status(run["status"]).lower()  # "finished", "failed", "interrupted"
    if run["status"] != "interrupted":
        ended = datetime.fromisoformat(run["ended_at"]) if run["ended_at"] else started
        how = f"{how} {_ended(started, ended, now)}"
    expired = (run.get("counts") or {}).get("expired", 0)  # board-moves 06
    gone = f" · {_plural(expired, 'Job')} expired" if expired else ""
    shown = {"state": run["status"], "said": f"Last Run {_moment(started, now)}, {how} · {mode}{gone}"}
    if run["status"] == "failed" and run["detail"]:
        shown["why"] = run["detail"]
    return {"run": shown, "start": start}


STOPS = ["Found", "Qualified", "Ready", "Sent", "Offer"]  # board-design 08: a Job's route, from found to an outcome
AT = {  # a column -> the stop of the route a Job in it is at, and that stop's name where it isn't the usual one
    "qualified": (1, None), "review": (1, "Review"), "ready": (2, None), "needs_you": (2, "You"),
    "unconfirmed": (3, None), "submitted": (3, None), "in_process": (4, "Reply"), "offer": (4, None),
}
SHORT_ENDINGS = {"The posting was taken down": "Taken down", "Withdrawn by you": "Withdrawn"}


def placed(row, application) -> tuple[str, bool]:
    """Where a Job is on the board: its column (or HIDDEN), and whether it was sent (what its route depends on)."""
    return column(row, application), row["stage"] == "applied"


def confirmed(where: str, application) -> bool:
    """Whether a Job in this column carries the CONFIRMED stamp: it was sent and a confirmation was observed."""
    return where in SENT and application is not None and application["submission_status"] == "Submitted"


def stop_at(where: str, sent: bool) -> int:
    """Which stop of the route a Job in this column is at. A Closed Job's is where it closed: after Sent when it was
    sent, else right after Found. A Job behind the toggle, which has no route, is at Found."""
    if where == HIDDEN:
        return 0
    if where == "closed":
        return STOPS.index("Offer") if sent else STOPS.index("Qualified")
    return AT[where][0]


def route(where: str, sent: bool) -> list[dict]:
    """A Job's route of stops, each passed, current or future (board-design 08). A Closed Job's route ends where it
    closed (see `stop_at`), at a stop that is closed rather than current (06: current is what to act on next, and a
    Closed Job has nothing left to do). Jobs behind the toggle have none."""
    if where == HIDDEN:
        return []
    at = stop_at(where, sent)
    if where == "closed":
        name, stops = "Closed", STOPS if sent else STOPS[:at + 1]
    else:
        name, stops = AT[where][1], STOPS
    here = "closed" if where == "closed" else "current"
    return [{"stop": name if i == at and name else stop,
             "state": "passed" if i < at else here if i == at else "future"} for i, stop in enumerate(stops)]


def status(where: str, card: dict, short_need: str | None) -> dict | None:
    """A Job's status chip, a word or two (board-design 08): what it needs from the Candidate ("go"), a follow-up
    that is due ("due"), a submission not confirmed ("warn"), else where it stands ("plain"). None where the route
    and the CONFIRMED stamp say it all."""
    if where == "needs_you":
        return {"text": short_need, "tone": "go"}
    if where == "unconfirmed":
        return {"text": "Not confirmed", "tone": "warn"}
    if card.get("follow_up", {}).get("due"):
        return {"text": "Follow up", "tone": "due"}
    text = {"qualified": "Queued", "review": "To review", "ready": "Ready to send", "offer": "Offer",
            "in_process": card.get("response"),
            "closed": SHORT_ENDINGS.get(card.get("reason"), card.get("reason"))}.get(where)
    return {"text": text, "tone": "plain"} if text else None


def next_decision(needs_you: list[dict]) -> dict | None:
    """The next decision the board puts first (board-design 08): the first Job that needs the Candidate, what it
    needs, and how many more wait; None when nothing waits."""
    if not needs_you:
        return None
    first = needs_you[0]
    return {"key": first["key"], "company": first["company"], "title": first["title"], "needs": first["reason"],
            "more": len(needs_you) - 1}


def board(tracker, settings, now: datetime) -> dict:
    """The whole board: its columns with their cards, the Jobs behind the toggle, the header, and the next decision.
    Each card lists the stages it can be moved to (and, when none, why it can't move)."""
    from . import moves  # moves reads this module's columns: imported here, not at the top
    applications = {a["job_uid"]: a for a in tracker.applications()}
    questions, timelines = tracker.open_question_counts(), tracker.timelines()
    columns = {key: [] for key, _, _ in [*COLUMNS, (HIDDEN, None, None)]}
    for row in tracker.jobs():
        application = applications.get(row["uid"])
        where, sent = placed(row, application)
        card = _card(row, settings, now)
        short_need = None
        if where == "needs_you":
            card["reason"], short_need = _needs(row, questions.get(row["uid"], 0))
        elif where == "closed":
            card["reason"] = ended(row, application)
        elif where == HIDDEN:
            card["reason"] = dropped(row, settings)
        if where != HIDDEN:
            _times(card, where, timelines.get(row["uid"], []), application, now)
            card["route"] = route(where, sent)
            shown = status(where, card, short_need)
            if shown:
                card["status"] = shown
            if confirmed(where, application):
                card["confirmed"] = True  # a confirmation was observed: the CONFIRMED stamp
        card["moves"], unmovable = moves.where_to(row, where)  # board-moves 02
        if unmovable:
            card["unmovable"] = unmovable
        if moves.can_apply_yourself(row, where):
            card["apply_yourself"] = True  # board-moves 07: the "I'll apply myself" button
        columns[where].append(card)
    return {"header": header(tracker.latest_run(), now, settings.get("apply.mode", "dry_run")),
            "columns": [{"key": key, "name": name, "side": side, "cards": columns[key]} for key, name, side in COLUMNS],
            "hidden": {"name": "Low fit and filtered out", "cards": columns[HIDDEN]},
            "next": next_decision(columns["needs_you"])}


def fit_summary(fit: dict) -> dict:
    """The Fit score on a card or a Latest search row: the score, its word and its chance (card-glance 02)."""
    return {"score": fit["total"], "word": BANDS[fit["band"]], "chance": chance.of_fit(fit["band"])}


def _card(row, settings, now: datetime) -> dict:
    """A Job's card: company and title; its Fit score with its word and chance, with the top strengths and lacking
    items of its explanation; its ATS match, only once one has been calculated; when its posting was published; and
    its location tags."""
    card = {"key": card_key(row["uid"]), "company": row["company"], "title": row["title"],
            "posted": posted(row["published_at"], now), "location_tags": location.tags(row)}  # card-glance 04
    fit = fit_of(row, settings.thresholds)
    if fit:
        card["fit"] = fit_summary(fit)
        card["strengths"] = [s["text"] for s in fit["strengths"]]
        card["lacking"] = [x["text"] for x in fit["lacking"]]
    ats = board_ats.summary(ats_of(row))  # job-board 13
    if ats:
        card["ats"] = ats
    return card
