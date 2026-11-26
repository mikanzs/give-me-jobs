"""Pending questions on the card (job-board 07): a Job's open questions as its detail lists them, each saying why the
agent didn't answer it and whether it is sensitive. Question ids never leave this module except as opaque keys."""
from __future__ import annotations

import hashlib
import hmac
import json
import re

from .. import answers, records
from ..actions import Actions, Refused
from ..apply import fields
from ..textutil import fold

NOT_OPEN = "This question is already answered, or no longer open. Reload the board."

PLACEHOLDER = re.compile(r"\s*(select|choose|--).*", re.IGNORECASE)  # a form's "Select...": no answer

WHY = [  # why the apply step didn't answer a question (its stored reason, see records), in plain words; the first wins
    (records.NOT_ANSWERED, lambda v: f"{v['what'][:1].upper()}{v['what'][1:]}: not in your Application answers yet"),
    (records.OPEN_QUESTION, "An open question only you can answer"),
    (records.PRIVACY_CONSENT, "A required privacy consent: your Application answers don't say whether you accept it"),
    (records.LEGAL_ATTESTATION, "A legal attestation: only you can make it"),
    (records.DEMOGRAPHIC, "A required personal question (such as gender or ethnicity) with no way to decline"),
    (records.CRIMINAL, "A background or criminal-history declaration: only you can make it"),
    (records.OTHER_COUNTRY, lambda v: f"Work authorization for a country other than {v['country']}"),
    (records.NO_OPTION, lambda v: f"None of the form's choices matches your answer ({v['value']})"),
    (records.UNRECOGNISED, "A required question the agent doesn't recognise"),
    (records.COVER_LETTER_REQUIRED, "The form requires a Cover letter, and none was written"),
    (records.UNKNOWN_UPLOAD, lambda v: f"The form asks for a file the agent doesn't know ({v['label']})"),
    (records.PAGE_NOT_CONFIRMED, "The application page didn't show this Job's title: check it's the right page"),
    (records.NO_FIELDS, "The application page showed no form the agent could fill"),
]


def question_key(q) -> str:
    """A Pending question's opaque key on the board: never its id."""
    return hashlib.sha256(f"board question {q['job_uid']} {q['id']}".encode()).hexdigest()[:16]


def why(reason: str | None) -> str:
    """Why the agent left a question to the Candidate, in plain words. A reason that is plain text matches as itself
    or followed by more ("mandatory privacy consent (enable ...)")."""
    reason = (reason or "").strip()
    for written, words in WHY:
        if isinstance(written, records.Format):
            values = written.read(reason)
            if values is not None:
                return words(values)
        elif reason == written or reason.startswith(written + " "):
            return words
    return "Needs your answer"  # never the stored words themselves: they may name files and codes


def _reused(settings) -> dict[str, str]:
    """The Candidate's answers to specific questions (see answers.approved), by question as the agent matches it."""
    return {fold(k): v for k, v in answers.approved(settings).items()}


def pending(tracker, settings, row) -> list[dict]:
    """The Job's open Pending questions, oldest first: each with its key, the form's words, why it waits on the
    Candidate, whether it is sensitive, and the form's choices (if any). A question the Candidate already answered
    for reuse carries that answer as a suggestion, unless it is sensitive: those are never pre-filled."""
    reused, out = _reused(settings), []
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
    return Actions(settings, tracker).answer(q["id"], text if isinstance(text, str) else "", remember=reuse)
