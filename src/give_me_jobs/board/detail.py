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

from .. import cover_letter, wording
from ..actions import BY_YOU, NOT_INTERESTED
from ..cv import ats as cv_ats
from ..cv.ats import decision_words
from ..explanation import BANDS, GAP_WORDS, METHOD_WORDS, fit_of
from ..profile import Profile, Taxonomy
from . import questions
from .model import _moment, card_key
from . import ats as board_ats
from ..ats_match import ats_of


def job(tracker, key: str):
    """The tracked Job whose card has this key, or None."""
    return next((row for row in tracker.jobs() if card_key(row["uid"]) == key), None)


def _eligibility(row) -> dict:
    """The Eligibility verdict, and the posting's own words it rests on (stored as "<CODE>: <evidence>; ...")."""
    code = row["eligibility"]
    said = (row["eligibility_evidence"] or "").removeprefix(f"{code}: ").strip() if code else ""
    return {"verdict": wording.eligibility(code), "evidence": [part for part in said.split("; ") if part]}


def _pairs(evidence: list[dict], bullets: dict[str, str]) -> list[dict]:
    """Evidence pairs as the Candidate reads them: the posting's words next to the Fact bank bullet proving them. A
    bullet no longer in the Fact bank proves nothing, so its pair isn't shown."""
    return [{"posting": p["quote"], "fact_bank": bullets[p["bullet_id"]]} for p in evidence if p["bullet_id"] in bullets]


def _fit(fit: dict, bullets: dict[str, str]) -> dict:
    """The full Fit breakdown: the score with its word and method, every component with its points, the strengths
    with their evidence pairs, the lacking items, the gaps by kind, and what the score can't know."""
    gaps = [{"kind": words, "terms": [g["term"] for g in fit["gaps"] if g["kind"] == kind]}
            for kind, words in GAP_WORDS.items()]
    return {"score": fit["total"], "word": BANDS[fit["band"]], "method": METHOD_WORDS[fit["method"]].capitalize(),
            "components": [{"label": c["label"], "points": c["points"], "weight": c["weight"], "found": c["found"],
                            "lacking": c["lacking"], "evidence": _pairs(c["evidence"], bullets)}
                           for c in fit["components"]],
            "strengths": [{"text": s["text"], "evidence": _pairs(s.get("evidence") or [], bullets)}
                          for s in fit["strengths"]],
            "lacking": [x["text"] for x in fit["lacking"]],
            "gaps": [g for g in gaps if g["terms"]], "caveats": fit["caveats"]}


# ------------------------------------------------- the timeline, in plain words
SOURCES = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "workable": "Workable",
           "smartrecruiters": "SmartRecruiters", "remotive": "Remotive", "remoteok": "Remote OK",
           "himalayas": "Himalayas", "jobicy": "Jobicy", "getonbrd": "Get on Board",
           "weworkremotely": "We Work Remotely"}
SCORING = {"heuristic": "rules-based scoring", "llm": "AI scoring"}
STATUS_WORDS = {"Applied": "Waiting for a Response", "Unconfirmed": "Unconfirmed", "In Review": "Response: in review",
                "Assessment": "Response: assessment", "Interview": "Response: interview",
                "Info Requested": "Response: information requested", "Offer": "Offer", "Rejected": "Rejected",
                "Withdrawn": "Withdrawn by you"}
EVALUATED = re.compile(r"(\S+) score=(\d+) \((\w+)\) eligibility=(\w+)")
PREPARED = re.compile(r"cv=.* \((\w+)\); cover=(yes|no)\b")
QUESTIONS = re.compile(r"(\d+) question\(s\) need your answer")


def _found_on(detail: str) -> str:
    """Where a Job was found (stored as "<source>: <url>"), by the name the Candidate knows it by."""
    source = detail.split(":", 1)[0].strip()
    return SOURCES.get(source, source.replace("_", " ").title())


def _evaluated(detail: str) -> str:
    match = EVALUATED.match(detail)
    if not match:
        return "Scored"
    stage, score, method, eligibility = match.groups()
    return (f"Scored: Fit score {score} ({SCORING.get(method, 'scored')}) · {wording.stage(stage)} · "
            f"{wording.eligibility(eligibility)}")


def _prepared(detail: str) -> str:
    match = PREPARED.match(detail)
    if not match:
        return "Application materials made"
    decision, cover = match.groups()
    cv = "your CV as it is" if decision == cv_ats.READY else f"a Tailored CV ({decision_words(decision).lower()})"
    return f"Application materials made: {cv}, {'a Cover letter' if cover == 'yes' else 'no Cover letter'}"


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
    questions = QUESTIONS.match(said)
    if questions:
        n = int(questions.group(1))
        return f"Blocked: {n} Pending question{'' if n == 1 else 's'} need{'s' if n == 1 else ''} your answer"
    return f"Blocked: {said}" if said else "Blocked"


def _submitted(said: str) -> str:
    seen = said.removeprefix("confirmation observed: ")
    return f"Submitted: the confirmation was seen ({seen})" if seen != said else "Submitted"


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
    status = next((s for s in sorted(STATUS_WORDS, key=len, reverse=True)
                   if detail == s or detail.startswith(s + " ")), None)
    if status is None:
        return "Status changed"
    note = detail[len(status):].strip()
    return f"{STATUS_WORDS[status]} ({note})" if note else STATUS_WORDS[status]


def _closed(detail: str) -> str:
    if detail.strip() == NOT_INTERESTED:
        return "Closed: you're not interested"
    return f"Closed: the posting was taken down ({detail})" if detail else "Closed: the posting was taken down"


def _drafted(detail: str) -> str:
    try:
        question = json.loads(detail)["q"]
    except (ValueError, KeyError, TypeError):
        return "The AI drafted an answer, checked against your Fact bank"
    return f'The AI drafted an answer to "{question}", checked against your Fact bank'


EVENTS = {  # each kind of timeline event, in plain words, from its stored detail
    "discovered": lambda detail: f"Found on {_found_on(detail)}",
    "duplicate_seen": lambda detail: f"Seen again on {_found_on(detail)}",
    "evaluated": _evaluated,
    "prepared": _prepared,
    "llm_answer": _drafted,
    "status": _status,
    "submitted": lambda detail: f"Submitted, {detail}" if detail.startswith(BY_YOU) else "Submitted",
    "answered": lambda detail: f'You answered a Pending question: "{detail}"',
    "unblocked": lambda detail: "Every Pending question answered: back to Qualified",
    "closed": _closed,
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
    row = job(tracker, key)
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


def detail(tracker, settings, row, now) -> dict:
    """The card detail of one tracked Job."""
    out = {"key": card_key(row["uid"]), "company": row["company"], "title": row["title"],
           "eligibility": _eligibility(row)}
    fit = fit_of(row, settings.thresholds)
    if fit:
        out["fit"] = _fit(fit, {b.id: b.text for b in Profile(settings.profile, Taxonomy({})).bullets})
    ats = board_ats.breakdown(ats_of(row), Profile(settings.profile, Taxonomy({})).references)  # job-board 13
    if ats:
        out["ats"] = ats
    out["questions"] = questions.pending(tracker, settings, row)  # job-board 07: Pending questions, answered in place
    events = tracker.timeline(row["uid"])
    out["files"] = files(row, events, settings, now)
    out["timeline"] = timeline(events, now)
    out["links"] = _links(row)
    letter = _cover_letter(row, settings)
    if letter:
        out["cover_letter"] = letter
    return out


# ------------------------------------------------- the Cover letter, and what the Candidate can do with it (job-board 08)
def _offered(row, now: str) -> list[str]:
    """What the Candidate can do with the letter now: approve a draft, have it rewritten, drop it while the form
    doesn't require one. Nothing once the application is sent or the Job is Closed."""
    if row["stage"] in ("applied", "closed"):
        return []
    can = {cover_letter.DRAFT: ["approve", "rewrite", "drop"], cover_letter.APPROVED: ["rewrite", "drop"],
           cover_letter.DROPPED: ["rewrite"], cover_letter.MISSING: ["rewrite"]}[now]
    return [c for c in can if not (c == "drop" and row["cover_letter_required"])]


def _cover_letter(row, settings) -> dict | None:
    """The Job's Cover letter as the card shows it: where it stands, its text to read, and what can be done with it.
    None when the Job needs no letter."""
    now = cover_letter.state(row)
    if now == cover_letter.NOT_NEEDED:
        return None
    out = {"state": wording.cover_letter(now), "can": _offered(row, now)}
    if row["cover_letter"]:
        readable = servable(row["cover_letter"], settings)
        text = cover_letter.paragraphs(str(readable)) if readable else []
        if text:
            out["text"] = text
        else:
            out["note"] = "The letter can't be shown here"
    if row["cover_letter_required"] and now not in (cover_letter.MISSING, cover_letter.SENT):
        out["required"] = "The application form requires a Cover letter, so it can't be dropped"
    return out
