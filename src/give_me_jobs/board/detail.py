"""What opening a card shows (the card detail): the Eligibility verdict with the posting's own words, the full Fit
breakdown, the Job's files, its timeline and its links. Everything here is in the glossary's words; internal ids and
codes never leave this module except as opaque keys."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from datetime import datetime
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import urlsplit

from .. import cover_letter, records, wording
from ..actions import BY_YOU, EXPIRED, NOT_INTERESTED
from ..cv import ats as cv_ats
from ..cv.ats import decision_words
from ..explanation import GAP_WORDS, METHOD_WORDS, fit_of
from ..profile import Profile, Taxonomy
from . import questions
from . import model
from .model import _moment, card_key
from . import ats as board_ats
from . import location
from ..ats_match import ats_of


def _eligibility(row) -> dict:
    """The Eligibility verdict, and the posting's own words it rests on; next to it, each location tag with the
    posting's words behind it (card-glance 04)."""
    return {"verdict": wording.eligibility(row["eligibility"]), **location.shown(row)}


def _pairs(evidence: list[dict], bullets: dict[str, str]) -> list[dict]:
    """Evidence pairs as the Candidate reads them: the posting's words next to the Fact bank bullet proving them. A
    bullet no longer in the Fact bank proves nothing, so its pair isn't shown."""
    return [{"posting": p["quote"], "fact_bank": bullets[p["bullet_id"]]} for p in evidence if p["bullet_id"] in bullets]


def _fit(fit: dict, bullets: dict[str, str]) -> dict:
    """The full Fit breakdown: the score with its word and method, every component with its points, the strengths
    with their evidence pairs, the lacking items, the gaps by kind, and what the score can't know."""
    gaps = [{"kind": words, "terms": [g["term"] for g in fit["gaps"] if g["kind"] == kind]}
            for kind, words in GAP_WORDS.items()]
    method = METHOD_WORDS[fit["method"]]  # "AI scoring" keeps its capitals: capitalize() would lower them
    return {**model.fit_summary(fit), "method": method[:1].upper() + method[1:],
            "components": [{"label": c["label"], "points": c["points"], "weight": c["weight"], "found": c["found"],
                            "lacking": c["lacking"], "evidence": _pairs(c["evidence"], bullets)}
                           for c in fit["components"]],
            "strengths": [{"text": s["text"], "evidence": _pairs(s.get("evidence") or [], bullets)}
                          for s in fit["strengths"]],
            "lacking": [x["text"] for x in fit["lacking"]],
            "gaps": [g for g in gaps if g["terms"]], "caveats": fit["caveats"]}


# ------------------------------------------------- the timeline, in plain words
SCORING = {"heuristic": "rules-based scoring", "llm": "AI scoring"}


def _found_on(detail: str) -> str:
    """Where a Job was found (stored as "<source>: <url>"), by the name the Candidate knows it by."""
    return wording.source(detail.split(":", 1)[0].strip())


def _evaluated(detail: str) -> str:
    scored = records.EVALUATED.read(detail)
    if not scored:
        return "Scored"
    return (f"Scored: Fit score {scored['score']} ({SCORING.get(scored['method'], 'scored')}) · "
            f"{wording.stage(scored['stage'])} · {wording.eligibility(scored['eligibility'])}")


def _rechecked(detail: str) -> str:
    """The rules' Eligibility worked out again after the rules changed (eligibility-fixes 03)."""
    read = records.RECHECKED.read(detail)
    if not read:
        return "Eligibility checked again with the updated rules"
    return (f"Eligibility checked again with the updated rules: {wording.eligibility(read['after'])} "
            f"(was {wording.eligibility(read['before'])})")


def _prepared(detail: str) -> str:
    made = records.PREPARED.read(detail)
    if not made:
        return "Application materials made"
    decision = made["decision"]
    cv = "your CV as it is" if decision == cv_ats.READY else f"a Tailored CV ({decision_words(decision).lower()})"
    return f"Application materials made: {cv}, {'a Cover letter' if made['cover'] == 'yes' else 'no Cover letter'}"


def _apply_detail(detail: str) -> str:
    """What the apply step said (stored as JSON, possibly cut short)."""
    try:
        return str(json.loads(detail).get("detail") or "")
    except (ValueError, AttributeError):
        return ""


def _filled(said: str) -> str:
    if said.startswith("form filled, not submitted (dry run)"):
        return "Form filled, not sent (dry run)"
    if said.startswith("CAPTCHA"):
        return "Form filled, but the site shows a CAPTCHA, which only you can solve"
    if said == "cancelled by you":
        return "Form filled, not sent: you cancelled it"
    return "Form filled, waiting for you to review and send it"


def _blocked(said: str) -> str:
    waiting = records.QUESTIONS_WAITING.read(said)
    if waiting:
        n = int(waiting["count"])
        return f"Blocked: {n} Pending question{'' if n == 1 else 's'} need{'s' if n == 1 else ''} your answer"
    return f"Blocked: {said}" if said else "Blocked"


def _submitted(said: str) -> str:
    seen = records.CONFIRMATION_SEEN.read(said)
    return f"Submitted: the confirmation was seen ({seen['seen']})" if seen else "Submitted"


APPLIED = {  # what the apply step's outcome says, from what it recorded
    "submitted": _submitted,
    "pending_verification": lambda said: "Sent, but no confirmation was seen: Unconfirmed until an email or you "
                                         "confirm it",
    "prepared": _filled,
    "blocked": _blocked,
    "manual": lambda said: f"Manual: {said}" if said else "Manual: apply on the employer's site",
    "failed": lambda said: f"Applying failed: {said}" if said else "Applying failed",
}


def _status(detail: str) -> str:
    """A status recorded on the Application (stored as "<status> <note>")."""
    read = records.read_status_event(detail, wording.APPLICATION_STATUSES)
    if read is None:
        return "Status changed"
    status, note = read
    return f"{wording.status_said(status)} ({note})" if note else wording.status_said(status)


def _closed(detail: str) -> str:
    if detail.strip() == NOT_INTERESTED:
        return "Closed: you're not interested"
    if detail.startswith(EXPIRED):  # "expired, posted 31 days ago"
        return f"Closed: {detail.strip()}"
    return f"Closed: the posting was taken down ({detail})" if detail else "Closed: the posting was taken down"


def _drafted(detail: str) -> str:
    try:
        question = json.loads(detail)["q"]
    except (ValueError, KeyError, TypeError):
        return "The AI drafted an answer, checked against your Fact bank"
    return f'The AI drafted an answer to "{question}", checked against your Fact bank'


PLACES = {"qualified": "Qualified", "review": "Review", "prepared": "Ready", "blocked": "Needs you",
          "manual": "Manual: you apply on the employer's site yourself", "low_fit": "Low fit"}
"""A stage the Candidate moved a Job to, or put it back in, as its timeline says it."""


def _place(stage: str) -> str:
    """Where the Candidate moved a Job, in plain words: never the stored stage code."""
    return PLACES.get(stage.strip()) or wording.stage(stage.strip())

EVENTS = {  # each kind of timeline event, in plain words, from its stored detail
    "discovered": lambda detail: f"Found on {_found_on(detail)}",
    "duplicate_seen": lambda detail: f"Seen again on {_found_on(detail)}",
    "evaluated": _evaluated,
    "eligibility_rechecked": _rechecked,
    "prepared": _prepared,
    "llm_answer": _drafted,
    "status": _status,
    "submitted": lambda detail: f"Submitted, {detail}" if detail.startswith(BY_YOU) else "Submitted",
    "answered": lambda detail: f'You answered a Pending question: "{detail}"',
    "unblocked": lambda detail: "Every Pending question answered: back to Qualified",
    "closed": _closed,
    "moved_by_you": lambda detail: f"You moved it to {_place(detail)}",  # board-moves 04
    "put_back": lambda detail: f"You put it back in {_place(detail)}",
    # Cover letter approval (job-board 08)
    "letter_held": lambda detail: "Not sent: the Cover letter is a draft waiting for your approval",
    "letter_approved": lambda detail: "You approved the Cover letter",
    "letter_rewritten": lambda detail: (f'The Cover letter was rewritten as you asked: "{detail}"' if detail
                                        else "The Cover letter was rewritten"),
    "letter_dropped": lambda detail: "You dropped the Cover letter: this Job is applied to without one",
    "letter_unblocked": lambda detail: "The required Cover letter is written: it waits for your approval",
}


def happened(event) -> str:
    """One timeline event in plain words. A kind no words are known for yet reads as its name, never its detail."""
    kind, detail = event["kind"], event["detail"] or ""
    if kind in EVENTS:
        return EVENTS[kind](detail)
    if kind.startswith("apply_") and kind[len("apply_"):] in APPLIED:
        return APPLIED[kind[len("apply_"):]](_apply_detail(detail))
    return kind.replace("_", " ").capitalize()


def timeline(events: list, now: datetime) -> list[dict]:
    """Everything that happened to the Job, oldest first: when, and what."""
    return [{"when": _moment(datetime.fromisoformat(e["at"]), now), "what": happened(e)} for e in events]


# ------------------------------------------------- the Job's files, and which of them the board may serve
FILE_TYPES = {  # the only kinds of file the board serves: suffix -> (content type, opened outside the browser)
    ".docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", True),
    ".pdf": ("application/pdf", True),
    ".png": ("image/png", False), ".jpg": ("image/jpeg", False), ".jpeg": ("image/jpeg", False),
}
SHOTS = [  # what a screenshot shows, by how the apply step ends its name (the longest ending first)
    ("_confirmation", "the confirmation page"), ("_after_submit", "the page after sending"),
    ("_unfilled", "the fields that couldn't be filled"), ("_filled", "the filled form"),
    ("_blocked", "where it stopped"), ("_errors", "the errors after sending"), ("_error", "the error"),
]
SCREENSHOT = re.compile(r'"([^"]+\.(?:png|jpe?g))"', re.IGNORECASE)


def _screenshots(detail: str) -> list[str]:
    """The screenshots an apply event recorded (stored as JSON, possibly cut short)."""
    try:
        return [str(s) for s in json.loads(detail).get("screenshots") or []]
    except (ValueError, AttributeError):
        return [s.replace("\\\\", "\\") for s in SCREENSHOT.findall(detail)]


def _shows(path: str) -> str:
    stem = PureWindowsPath(path).stem if "\\" in path else PurePosixPath(path).stem
    return next((words for ending, words in SHOTS if stem.endswith(ending)), "the application page")


def recorded(row, events) -> list[tuple[str, str, str | None]]:
    """The files recorded on the Job: its Tailored CV, its Cover letter, and the screenshots taken while applying,
    each as (what it is, its path, when it was taken)."""
    files = [("Tailored CV", row["cv_version"], None), ("Cover letter", row["cover_letter"], None)]
    files += [(f"Screenshot: {_shows(shot)}", shot, e["at"]) for e in events if e["kind"].startswith("apply_")
              for shot in _screenshots(e["detail"] or "")]
    return [(label, path, at) for label, path, at in files if path]


def file_key(uid: str, path: str) -> str:
    """A recorded file's opaque key on the board: never its name or its folder."""
    return hashlib.sha256(f"board file {uid} {path}".encode()).hexdigest()[:16]


def _inside(path: Path, folder: Path) -> bool:
    path, folder = os.path.normcase(str(path)), os.path.normcase(str(folder))
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:  # on another drive
        return False


def servable(path: str, settings) -> Path | None:
    """The file at `path`, when the board may serve it: a document or a picture that is really inside the data
    folder, once every link on the way has been followed. None otherwise."""
    try:
        real = Path(path).resolve(strict=True)
        return real if real.is_file() and real.suffix.lower() in FILE_TYPES and _inside(
            real, settings.data_dir.resolve(strict=True)) else None
    except (OSError, ValueError, RuntimeError):
        return None


def _master_cv(path: str, settings) -> bool:
    try:
        return Path(path).resolve() == settings.path("master_cv")
    except (OSError, ValueError, RuntimeError):
        return False


def _why_not(path: str, settings) -> str:
    """Why the board doesn't open a recorded file."""
    try:
        real = Path(path).resolve(strict=True)
    except (OSError, ValueError, RuntimeError):
        return "The file is no longer there"
    if not _inside(real, settings.data_dir.resolve()):
        return "Kept outside your data folder, so the board doesn't open it"
    return "Not a document or a picture, so the board doesn't open it"


def files(row, events, settings, now: datetime) -> list[dict]:
    """The Job's files as the detail offers them: what each is, when it was taken, and how to open it (or why the
    board doesn't)."""
    out = []
    for label, path, at in recorded(row, events):
        if label == "Tailored CV" and _master_cv(path, settings):
            out.append({"label": "CV", "note": "No Tailored CV: your master CV is used as it is"})
            continue
        entry = {"label": label, **({"when": _moment(datetime.fromisoformat(at), now)} if at else {})}
        if servable(path, settings):
            entry["open"] = f"/api/cards/{card_key(row['uid'])}/files/{file_key(row['uid'], path)}"
        else:
            entry["note"] = _why_not(path, settings)
        out.append(entry)
    return out


def file(tracker, settings, key: str, fkey: str) -> tuple[Path, str, bool] | None:
    """The file to serve for this card and file key: its path, content type, and whether it opens outside the
    browser. None unless it is recorded on that very Job and the board may serve it (see `servable`)."""
    row = model.card(tracker, key)
    if row is None:
        return None
    for _, path, _ in recorded(row, tracker.timeline(row["uid"])):
        if hmac.compare_digest(file_key(row["uid"], path), fkey):
            real = servable(path, settings)
            return (real, *FILE_TYPES[real.suffix.lower()]) if real else None
    return None


def _links(row) -> list[dict]:
    """The posting and its application page. Only web addresses are offered: a posting is untrusted data, and any
    other kind of link (javascript:, file:) could act on the Candidate's machine."""
    links = [("The posting", row["url"]), ("The application page", row["apply_url"])]
    return [{"label": label, "url": url} for label, url in links
            if url and urlsplit(url.strip()).scheme.lower() in ("http", "https") and urlsplit(url.strip()).netloc]


# ------------------------------------------------- the Job's route, dated like a statement (board-design 09)
def _dated(at: str) -> dict:
    """A stop's date: the day as the board says it, and the time apart."""
    moment = datetime.fromisoformat(at)
    return {"when": model.day(moment.date()), "time": f"{moment:%H:%M}"}


def route(row, application, events: list) -> list[dict]:
    """The Job's route as the board shows it, each stop it reached with the day and time it reached it, from the
    events the tracker recorded. A passed stop is dated by the first event that left the Job at that very stop; the
    current stop by when the Job entered the column it is in. A stop no event puts the Job at (one it skipped, or one
    still ahead) has no date: the detail never invents one."""
    where, sent = model.placed(row, application)
    reached: dict[int, str] = {}
    for event in events:
        could = model.could_be_in(event)
        stops = {model.stop_at(c, sent) for c in could} if could else set()
        if len(stops) == 1:
            reached.setdefault(stops.pop(), event["at"])
    entered = model.entered(events, where)
    out = []
    for i, stop in enumerate(model.route(where, sent)):
        at = reached.get(i) if stop["state"] == "passed" else (
            entered.isoformat() if entered and stop["state"] in ("current", "closed") else None)
        out.append({**stop, **(_dated(at) if at else {})})
    return out


def detail(tracker, settings, row, now) -> dict:
    """The card detail of one tracked Job."""
    out = {"key": card_key(row["uid"]), "company": row["company"], "title": row["title"],
           "eligibility": _eligibility(row), "posted": model.posted(row["published_at"], now)}  # board-design 09
    fit = fit_of(row, settings.thresholds)
    if fit:
        out["fit"] = _fit(fit, {b.id: b.text for b in Profile(settings.profile, Taxonomy({})).bullets})
    ats = board_ats.breakdown(ats_of(row), Profile(settings.profile, Taxonomy({})).references)  # job-board 13
    if ats:
        out["ats"] = ats
    out["questions"] = questions.pending(tracker, settings, row)  # job-board 07: Pending questions, answered in place
    events = tracker.timeline(row["uid"])
    application = tracker.application(row["uid"])
    out["route"] = route(row, application, events)  # board-design 09
    if model.confirmed(model.column(row, application), application):
        out["confirmed"] = True  # a confirmation was observed: the CONFIRMED stamp, as on its row
    out["files"] = files(row, events, settings, now)
    out["timeline"] = timeline(events, now)
    out["links"] = _links(row)
    letter = _cover_letter(row, settings)
    if letter:
        out["cover_letter"] = letter
    return out


# ------------------------------------------------- the Cover letter, and what the Candidate can do with it (job-board 08)
def _offered(row, letter: str) -> list[str]:
    """What the Candidate can do with the letter now: approve a draft, have it rewritten, drop it while the form
    doesn't require one. Nothing once the application is sent or the Job is Closed."""
    if row["stage"] in ("applied", "closed"):
        return []
    can = {cover_letter.DRAFT: ["approve", "rewrite", "drop"], cover_letter.APPROVED: ["rewrite", "drop"],
           cover_letter.DROPPED: ["rewrite"], cover_letter.MISSING: ["rewrite"]}[letter]
    return [c for c in can if not (c == "drop" and row["cover_letter_required"])]


def _cover_letter(row, settings) -> dict | None:
    """The Job's Cover letter as the card shows it: where it stands, its text to read, and what can be done with it.
    None when the Job needs no letter."""
    letter = cover_letter.state(row)
    if letter == cover_letter.NOT_NEEDED:
        return None
    out = {"state": wording.cover_letter(letter), "can": _offered(row, letter)}
    if row["cover_letter"]:
        readable = servable(row["cover_letter"], settings)
        text = cover_letter.paragraphs(str(readable)) if readable else []
        if text:
            out["text"] = text
        else:
            out["note"] = "The letter can't be shown here"
    if row["cover_letter_required"] and letter not in (cover_letter.MISSING, cover_letter.SENT):
        out["required"] = "The application form requires a Cover letter, so it can't be dropped"
    return out
