"""The Candidate's own updates to the tracker: a status they learned about, a submission they confirm, a Pending
question they answer, a Job they're not interested in. The CLI and the board call these same operations, so both
make the same tracker changes and timeline events and can never disagree."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .textutil import add_business_days, today

STATUSES = ("Applied", "In Review", "Assessment", "Interview", "Info Requested", "Offer", "Rejected", "Withdrawn")
"""The statuses the Candidate can record on an Application. Unconfirmed isn't one: only an observed submission
attempt is Unconfirmed, and confirming it takes evidence (`confirm_submission`)."""

BY_YOU = "confirmed by you: "
"""Marks confirmation evidence the Candidate gave, as opposed to evidence the agent observed (a confirmation page,
an application id, an email)."""

NOT_INTERESTED = "not interested"
"""Why a Job the Candidate dismissed is Closed."""


class Refused(Exception):
    """An update the tracker can't take; the message says why, in plain words."""


def reuse_file(settings) -> Path:
    """Where the answers the Candidate chose to reuse on other applications are kept."""
    return settings.data_dir / "approved_answers.json"


class Actions:
    def __init__(self, settings, tracker, approved_path: Path):
        self.s, self.tracker = settings, tracker
        self.approved_path = approved_path  # answers the Candidate chose to reuse on other applications

    def record_status(self, uid: str, status: str, note: str = "") -> str:
        """A status the Candidate learned about (a Response, an Offer, a rejection, a withdrawal), with an optional
        note, recorded on the Job's Application and in its timeline. Returns the status as the tracker spells it."""
        status = self._status(status)
        j = self._job(uid)
        if self.tracker.application(j["uid"]) is None:
            raise Refused("This Job has no Application yet: if you applied, confirm the submission first, saying "
                          "what confirms it.")
        self.tracker.set_status(j["uid"], status, note)
        return status

    def confirm_submission(self, uid: str, evidence: str, status: str = "Applied") -> str:
        """The Job's Application is Submitted, confirmed by the Candidate with this evidence (an application id, a
        confirmation email, "I applied myself on their site"). The Application is created when there is none, as for
        a Job the Candidate applied to themselves; an existing one keeps the date it was sent, its CV and its
        follow-up date. Returns the Application's id."""
        evidence = (evidence or "").strip()
        if not evidence:
            raise Refused("Say what confirms the submission: an application id, a confirmation email, or that you "
                          "applied yourself on their site.")
        status = self._status(status)
        j = self._job(uid)
        had = self.tracker.application(j["uid"])
        fields = {"submission_status": "Submitted", "current_status": status,
                  "confirmation_evidence": BY_YOU + evidence}
        unless_known = {"application_date": today(), "application_url": j["apply_url"],
                        "cv_version": Path(j["cv_version"]).name if j["cv_version"] else "master",
                        "follow_up_date": add_business_days(
                            date.today(), int(self.s.get("monitor.follow_up_business_days", 10))).isoformat()}
        fields.update({k: v for k, v in unless_known.items() if not (had and had[k])})
        app_id = self.tracker.record_application(j["uid"], **fields)
        self.tracker.update_job(j["uid"], stage="applied")
        self.tracker.event(j["uid"], "submitted", BY_YOU + evidence)
        self.tracker.set_status(j["uid"], status)
        return app_id

    def answer(self, qid: int, text: str, remember: bool = False) -> bool:
        """The Candidate's answer to a Pending question; with `remember`, it is reused for the same question on other
        applications. A Blocked Job whose last open question this was goes back to Qualified, so the next Run picks
        it up. Returns whether it did."""
        q = self.tracker.question(qid)
        if q is None:
            raise Refused("question not found")
        text = (text or "").strip()
        if not text:
            raise Refused("An answer can't be empty.")
        self.tracker.answer_question(qid, text)
        self.tracker.event(q["job_uid"], "answered", q["question"])
        if remember:
            reused = {**self.reused(), q["question"]: text}
            self.approved_path.write_text(json.dumps(reused, indent=2, ensure_ascii=False), encoding="utf-8")
        job = self.tracker.job(q["job_uid"])
        unblocked = job is not None and job["stage"] == "blocked" and not self.tracker.open_questions(job["uid"])
        if unblocked:
            self.tracker.update_job(job["uid"], stage="qualified")
            self.tracker.event(job["uid"], "unblocked", "every Pending question answered")
        return unblocked

    def reused(self) -> dict[str, str]:
        """The answers the Candidate chose to reuse on other applications, by question (as the form asked it)."""
        return json.loads(self.approved_path.read_text(encoding="utf-8")) if self.approved_path.exists() else {}

    def dismiss(self, uid: str) -> None:
        """A Job the Candidate isn't interested in: Closed, with that reason, without ever being applied to. A Job
        already sent (Submitted or Unconfirmed) is withdrawn instead, and a Closed one stays as it is."""
        j = self._job(uid)
        sent = self.tracker.application(j["uid"])
        if j["stage"] == "applied" or (sent and sent["submission_status"] in ("Submitted", "Pending")):
            raise Refused("This Job has an Application: record it as Withdrawn instead.")
        if j["stage"] == "closed":
            raise Refused("This Job is already Closed.")
        self.tracker.update_job(j["uid"], stage="closed", notes=NOT_INTERESTED)
        self.tracker.event(j["uid"], "closed", NOT_INTERESTED)

    def _job(self, uid: str):
        j = self.tracker.job(uid)
        if j is None:
            raise Refused("Job not found")
        return j

    @staticmethod
    def _status(status: str) -> str:
        known = {s.lower(): s for s in STATUSES}
        if (status or "").strip().lower() not in known:
            raise Refused(f"'{status}' is not a status: use one of {', '.join(STATUSES)}.")
        return known[status.strip().lower()]
