"""The Candidate's own updates to the tracker: a status they learned about, a submission they confirm, a Pending
question they answer, a Job they're not interested in. The CLI and the board call these same operations, so both
make the same tracker changes and timeline events and can never disagree."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import answers
from .apply.fields import asks_years_in_product
from .checks import YEARS_KEY, answered_years
from .db import CHOSEN_STAGES
from .textutil import add_business_days, today

OFFER_ENDINGS = ("Offer Accepted", "Offer Declined")  # how an Offer ends: recorded only once there is an Offer
STATUSES = ("Applied", "In Review", "Assessment", "Interview", "Info Requested", "Offer", "Rejected", "Withdrawn",
            *OFFER_ENDINGS)
"""The statuses the Candidate can record on an Application. Unconfirmed isn't one: only an observed submission
attempt is Unconfirmed, and confirming it takes evidence (`confirm_submission`)."""

BY_YOU = "confirmed by you: "
"""Marks confirmation evidence the Candidate gave, as opposed to evidence the agent observed (a confirmation page,
an application id, an email)."""

YEARS_AS_NUMBER = ("Give your years of experience in product as a whole number of years, such as 8 or 8+: forms "
                   "and the minimum-years Knockout check both read it from your Application answers.")

NOT_INTERESTED = "not interested"
"""Why a Job the Candidate dismissed is Closed."""

EXPIRED = "expired"
"""Why a Job not applied to was closed by a Run: its posting grew older than the Candidate's limit."""

YOU_APPLY = "you apply on the employer's site yourself"
"""The notes of a Job the Candidate chose to apply to themselves (Manual)."""

def _where_it_was(text: str | None) -> dict | None:
    """A stored record of where a Job was ({stage, ...}), or None when there is none or it can't be read."""
    try:
        value = json.loads(text or "null")
    except ValueError:
        return None
    return value if isinstance(value, dict) and value.get("stage") else None


def placement(row) -> dict | None:
    """Where a Job the Candidate moved came from ({stage, notes}), while it is in the stage they chose; else None."""
    return _where_it_was(row["placed"]) if row["stage"] in CHOSEN_STAGES else None


def reopening(row) -> dict | None:
    """What reopening a Closed Job restores ({stage, notes, placed}): kept when the Candidate closed it, or when it
    expired; None for any other closing (a posting taken down stays Closed)."""
    return _where_it_was(row["reopen"]) if row["stage"] == "closed" else None


def way_back(row) -> str | None:
    """The stage putting a Job back returns it to: where it was before the Candidate moved or closed it."""
    was = placement(row) or reopening(row)
    return was["stage"] if was else None


class Refused(Exception):
    """An update the tracker can't take; the message says why, in plain words."""


def job(tracker, uid: str):
    """The tracked Job with this id (or id prefix); Refused when there is none."""
    j = tracker.job(uid)
    if j is None:
        raise Refused("Job not found")
    return j


class Actions:
    def __init__(self, settings, tracker):
        self.s, self.tracker = settings, tracker

    def record_status(self, uid: str, status: str, note: str = "") -> str:
        """A status the Candidate learned about (a Response, an Offer, a rejection, a withdrawal), with an optional
        note, recorded on the Job's Application and in its timeline. Returns the status as the tracker spells it."""
        status = self._status(status)
        j = self._job(uid)
        sent = self.tracker.application(j["uid"])
        if sent is None:
            raise Refused("This Job has no Application yet: if you applied, confirm the submission first, saying "
                          "what confirms it.")
        if status in OFFER_ENDINGS and sent["current_status"] != "Offer":
            raise Refused("Only an Offer can be accepted or declined: record the Offer first.")
        self.tracker.set_status(j["uid"], status, note)
        return status

    def confirm_submission(self, uid: str, evidence: str, status: str = "Applied") -> str:
        """The Job's Application is Submitted, confirmed by the Candidate with this evidence (an application id, a
        confirmation email, "I applied myself on their site"). The Application is created when there is none, as for
        a Job the Candidate applied to themselves; an existing one keeps the date it was sent, its CV, its
        follow-up date and the confirmation already recorded (one the agent observed stays). The evidence is always
        in the timeline. Returns the Application's id."""
        evidence = (evidence or "").strip()
        if not evidence:
            raise Refused("Say what confirms the submission: an application id, a confirmation email, or that you "
                          "applied yourself on their site.")
        status = self._status(status)
        j = self._job(uid)
        had = self.tracker.application(j["uid"])
        fields = {"submission_status": "Submitted", "current_status": status}
        unless_known = {"confirmation_evidence": BY_YOU + evidence, "application_date": today(),
                        "application_url": j["apply_url"],
                        "cv_version": Path(j["cv_version"]).name if j["cv_version"] else "master",
                        "follow_up_date": add_business_days(date.today(), self.s.follow_up_days).isoformat()}
        fields.update({k: v for k, v in unless_known.items() if not (had and had[k])})
        app_id = self.tracker.record_application(j["uid"], **fields)
        self.tracker.update_job(j["uid"], stage="applied")
        self.tracker.event(j["uid"], "submitted", BY_YOU + evidence)
        self.tracker.set_status(j["uid"], status)
        return app_id

    def answer(self, qid: int, text: str, remember: bool = False) -> bool:
        """The Candidate's answer to a Pending question; with `remember`, it is one of their Application answers from
        now on, given to every form asking the same question (refused, and nothing saved, while the answers file is
        the fictional example candidate's). A Blocked Job whose last open question this was goes back to Qualified,
        so the next Run picks it up. Returns whether it did.

        The years of product experience are one answer for every form, the Candidate's Application answer, which the
        minimum-years Knockout check reads too: answering that question saves it there, reused or not, and only as a
        whole number of years, so a form and the check never state different numbers."""
        q = self.tracker.question(qid)
        if q is None:
            raise Refused("question not found")
        text = (text or "").strip()
        if not text:
            raise Refused("An answer can't be empty.")
        years = None
        if asks_years_in_product(q["question"]):
            years = answered_years(text)
            if years is None:
                raise Refused(YEARS_AS_NUMBER)
        if remember or years is not None:
            try:
                answers.path(self.s)
            except answers.NotPersonal as e:
                raise Refused(str(e)) from None
        self.tracker.answer_question(qid, text)
        self.tracker.event(q["job_uid"], "answered", q["question"])
        if years is not None:
            answers.save(self.s, {YEARS_KEY: years})
        elif remember:
            answers.remember(self.s, q["question"], text)
        job = self.tracker.job(q["job_uid"])
        unblocked = job is not None and job["stage"] == "blocked" and not self.tracker.open_questions(job["uid"])
        if unblocked:
            self.tracker.update_job(job["uid"], stage="qualified")
            self.tracker.event(job["uid"], "unblocked", "every Pending question answered")
        return unblocked

    def dismiss(self, uid: str) -> None:
        """A Job the Candidate isn't interested in: Closed, with that reason, without ever being applied to. A Job
        already sent (Submitted or Unconfirmed) is withdrawn instead, and a Closed one stays as it is. Putting it
        back (`put_back`) returns it to where it was."""
        self.close(uid, NOT_INTERESTED)

    def close(self, uid: str, reason: str, said: str | None = None) -> None:
        """Closes a Job not applied to, for this reason (its notes), keeping where it was so it can be put back. The
        timeline records `said`, or the reason."""
        j = self._job(uid)
        sent = self.tracker.application(j["uid"])
        if j["stage"] == "applied" or (sent and sent["submission_status"] in ("Submitted", "Pending")):
            raise Refused("This Job has an Application: record it as Withdrawn instead.")
        if j["stage"] == "closed":
            raise Refused("This Job is already Closed.")
        was = {"stage": j["stage"], "notes": j["notes"], "placed": placement(j)}
        self.tracker.update_job(j["uid"], stage="closed", notes=reason, reopen=was, placed=None)
        self.tracker.event(j["uid"], "closed", said or reason)

    def place(self, uid: str, stage: str) -> None:
        """The Candidate puts a Job not applied to in Review (to look at it first) or Manual (to apply on the
        employer's site themselves). It stays there when its scores are worked out again, and putting it back
        returns it to where the agent had it."""
        if stage not in CHOSEN_STAGES:
            raise Refused("A Job can be put in Review or Manual.")
        j = self._job(uid)
        if j["stage"] in ("applied", "closed", "filtered_out", "new"):
            raise Refused("Only a scored Job that isn't Closed or applied to can be moved there.")
        was = placement(j) or {"stage": j["stage"], "notes": j["notes"]}  # where the agent had it, kept on a 2nd move
        notes = YOU_APPLY if stage == "manual" else j["notes"]
        self.tracker.update_job(j["uid"], stage=stage, notes=notes, placed=was)
        self.tracker.event(j["uid"], "moved_by_you", stage)

    def put_back(self, uid: str) -> str:
        """A Job the Candidate moved or closed goes back to where it was before. Returns that stage."""
        j = self._job(uid)
        if j["stage"] == "closed":
            was = reopening(j)
            if was is None:
                raise Refused("This Job was closed because its posting was taken down, or before the board kept "
                              "where it was: it stays in Closed.")
            self.tracker.update_job(j["uid"], stage=was["stage"], notes=was.get("notes"), placed=was.get("placed"),
                                    reopen=None)
        else:
            was = placement(j)
            if was is None:
                raise Refused("This Job is where the agent put it: there is nowhere to put it back to.")
            self.tracker.update_job(j["uid"], stage=was["stage"], notes=was.get("notes"), placed=None)
        self.tracker.event(j["uid"], "put_back", was["stage"])
        return was["stage"]

    def _job(self, uid: str):
        return job(self.tracker, uid)

    @staticmethod
    def _status(status: str) -> str:
        known = {s.lower(): s for s in STATUSES}
        if (status or "").strip().lower() not in known:
            raise Refused(f"'{status}' is not a status: use one of {', '.join(STATUSES)}.")
        return known[status.strip().lower()]
