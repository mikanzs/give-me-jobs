"""The free text the agent stores in the tracker (a timeline event's detail, a Job's notes, a Pending question's
reason) and how the board reads it back: each format's writer next to its reader, so a change to the wording can't
silently break what the board shows. Moving to structured storage is a later step."""
from __future__ import annotations

import re
from string import Formatter
from typing import Iterable


class Format:
    """One kind of stored text, from a template ("stale: published {days} days ago"): `write` fills it in, `read`
    gives the values back (as text), or None for text of another kind. `shapes` narrows what a value may look like
    (a code, a number), so text around it can't be mistaken for it."""

    def __init__(self, template: str, **shapes: str):
        self.template = template
        parts = []
        for literal, name, _, _ in Formatter().parse(template):
            parts.append(re.escape(literal))
            if name:
                parts.append(f"(?P<{name}>{shapes.get(name, '.+?')})")
        self.pattern = re.compile("".join(parts), re.DOTALL)

    def write(self, **values) -> str:
        return self.template.format(**values)

    def read(self, text: str | None) -> dict[str, str] | None:
        found = self.pattern.fullmatch((text or "").strip())
        return found.groupdict() if found else None


# ---------------------------------------------------------------- timeline events
CODE, NUMBER = r"\w+", r"\d+"
EVALUATED = Format("{stage} score={score} ({method}) eligibility={eligibility}",  # "evaluated"
                   stage=CODE, score=NUMBER, method=CODE, eligibility=CODE)
RECHECKED = Format("eligibility={before} -> {after}", before=CODE, after=CODE)  # "eligibility_rechecked"
PREPARED = Format("cv={cv} ({decision}); cover={cover} ({why})", decision=CODE, cover="yes|no")  # "prepared"
CONFIRMATION_SEEN = Format("confirmation observed: {seen}")  # what the apply step says of a submission it saw
QUESTIONS_WAITING = Format("{count} question(s) need your answer", count=NUMBER)  # what the apply step says when Blocked


def status_event(status: str, note: str = "") -> str:
    """A "status" event: the status recorded on the Application, then the Candidate's note, if any."""
    return f"{status} {note}".strip()


def read_status_event(detail: str | None, known: Iterable[str]) -> tuple[str, str] | None:
    """The status (one of `known`) and the note of a "status" event; None when it names no known status."""
    detail = (detail or "").strip()
    status = next((s for s in sorted(known, key=len, reverse=True) if detail == s or detail.startswith(s + " ")),
                  None)
    return None if status is None else (status, detail[len(status):].strip())


# ---------------------------------------------------------------- a Job's notes and Eligibility evidence
STALE = Format("stale: published {days} days ago", days=NUMBER)  # why a Job was filtered out for its posting's age
TITLE_EXCLUDED = Format("title contains '{words}'")  # why a Job was filtered out for its title
VERIFY_HIRING = Format("{eligibility}: verify Brazil hiring before applying")  # why a Job not ELIGIBLE is in Review
CV_REVIEW = "CV manual review"  # how the notes of a Job Blocked on its CV start
COVER_LETTER_REQUIRED = "cover letter required"  # how a Job's notes, or a question's reason, start when a letter is


def eligibility_summary(code: str, evidence: list[str]) -> str:
    """A Job's Eligibility evidence as stored: its verdict's code, then each piece of evidence."""
    return f"{code}: " + "; ".join(evidence)


def eligibility_evidence(code: str | None, summary: str | None) -> list[str]:
    """The pieces of evidence of a stored Eligibility summary (without its code)."""
    said = (summary or "").strip()
    said = said.removeprefix(f"{code}:").strip() if code else said
    return [part for part in said.split("; ") if part.strip()]


# ---------------------------------------------------------------- why the apply step left a question to the Candidate
NOT_ANSWERED = Format("{what} — not answered in application_answers.yaml")
NO_OPTION = Format("no option matches '{value}'")
UNKNOWN_UPLOAD = Format("unknown file upload '{label}'")
OTHER_COUNTRY = Format("work authorization for a country other than {country}")
OPEN_QUESTION = "open question needs your answer"
PRIVACY_CONSENT = "mandatory privacy consent"
LEGAL_ATTESTATION = "legal attestation"
DEMOGRAPHIC = "mandatory demographic question"
CRIMINAL = "background/criminal declaration"
UNRECOGNISED = "unrecognised required question"
PAGE_NOT_CONFIRMED = "role/company not confirmed on page"
NO_FIELDS = "no fields found"
