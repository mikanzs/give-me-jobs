"""Pending questions on the card (job-board 07): a Job's open questions as its detail lists them, each saying why the
agent didn't answer it and whether it is sensitive. Question ids never leave this module except as opaque keys."""
from __future__ import annotations

import hashlib
import hmac
import json
import re

from ..actions import Actions, Refused, reuse_file
from ..apply import fields
from ..textutil import fold

NOT_OPEN = "This question is already answered, or no longer open. Reload the board."

PLACEHOLDER = re.compile(r"\s*(select|choose|--).*", re.IGNORECASE)  # a form's "Select...": no answer

WHY = [  # why the apply step didn't answer a question (its stored reason), in plain words; the first match wins
    (r"(.+) — not answered in application_answers\.yaml",
     lambda m: f"{m[1][:1].upper()}{m[1][1:]}: not in your Application answers yet"),
    (r"open question needs your answer", "An open question only you can answer"),
    (r"mandatory privacy consent\b.*",
     "A required privacy consent: your Application answers don't say whether you accept it"),
    (r"legal attestation", "A legal attestation: only you can make it"),
    (r"mandatory demographic question",
     "A required personal question (such as gender or ethnicity) with no way to decline"),
    (r"background/criminal declaration", "A background or criminal-history declaration: only you can make it"),
    (r"work authorization for a country other than (.+)", lambda m: f"Work authorization for a country other than "
                                                                    f"{m[1]}"),
    (r"no option matches '(.*)'", lambda m: f"None of the form's choices matches your answer ({m[1]})"),
    (r"unrecogni[sz]ed required question", "A required question the agent doesn't recognise"),
    (r"cover letter required.*", "The form requires a Cover letter, and none was written"),
    (r"unknown file upload '(.*)'", lambda m: f"The form asks for a file the agent doesn't know ({m[1]})"),
    (r"role/company not confirmed on page",
     "The application page didn't show this Job's title: check it's the right page"),
    (r"no fields found", "The application page showed no form the agent could fill"),
]


def question_key(q) -> str:
    """A Pending question's opaque key on the board: never its id."""
    return hashlib.sha256(f"board question {q['job_uid']} {q['id']}".encode()).hexdigest()[:16]


def why(reason: str | None) -> str:
    """Why the agent left a question to the Candidate, in plain words."""
    for pattern, words in WHY:
        match = re.fullmatch(pattern, (reason or "").strip())
        if match:
            return words(match) if callable(words) else words
    return "Needs your answer"  # never the stored words themselves: they may name files and codes


def _reused(settings, tracker) -> dict[str, str]:
    """The answers the Candidate gave for reuse on other applications (in their Application answers, or answering
    with reuse), by question as the agent matches it."""
    given = {fold(k): v for k, v in (settings.answers.get("approved_answers") or {}).items()}
    given.update({fold(k): v for k, v in Actions(settings, tracker, reuse_file(settings)).reused().items()})
    return {k: str(v) for k, v in given.items() if v is not None and str(v).strip()}


def pending(tracker, settings, row) -> list[dict]:
    """The Job's open Pending questions, oldest first: each with its key, the form's words, why it waits on the
    Candidate, whether it is sensitive, and the form's choices (if any). A question the Candidate already answered
    for reuse carries that answer as a suggestion, unless it is sensitive: those are never pre-filled."""
    reused, out = _reused(settings, tracker), []
    for q in tracker.open_questions(row["uid"]):
        options = [o for o in json.loads(q["options"] or "[]") if o and not PLACEHOLDER.fullmatch(o)]
        entry = {"key": question_key(q), "question": q["question"], "why": why(q["reason"]),
                 "sensitive": fields.sensitive(q["question"], q["field_type"] or "", options), "options": options}
        if not entry["sensitive"] and fold(q["question"]) in reused:
            entry["suggested"] = reused[fold(q["question"])]
        out.append(entry)
    return out


def answer(tracker, settings, row, key: str, text, reuse: bool) -> bool:
    """The Candidate's answer to the Job's open question with this key, given on its card: the same operation as
    `gmj answer` (with `reuse`, as `--remember`). Returns whether the Job left Blocked; raises Refused, saying why,
    when the question isn't open on this Job or the answer is blank."""
    q = next((q for q in tracker.open_questions(row["uid"]) if hmac.compare_digest(question_key(q), str(key))), None)
    if q is None:
        raise Refused(NOT_OPEN)
    return Actions(settings, tracker, reuse_file(settings)).answer(q["id"], text if isinstance(text, str) else "",
                                                                     remember=reuse)
