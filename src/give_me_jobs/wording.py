"""How the tracker's stored codes read to the Candidate (the glossary's words): a Job's stage, its Eligibility, the
outcome of preparing its materials, and a Run's Apply mode and status. The codes stay as they are for storage and the
board; every Candidate-facing line uses these words instead."""
from __future__ import annotations

STAGES = {"new": "New (not scored yet)", "qualified": "Qualified", "review": "In the review queue",
          "prepared": "Ready", "blocked": "Blocked", "manual": "Manual (you apply on the employer's site)",
          "applied": "Has an Application", "low_fit": "Low fit", "filtered_out": "Filtered out", "closed": "Closed"}
ELIGIBILITY = {"ELIGIBLE": "Hires where you live", "LIKELY": "Likely hires where you live",
               "UNCLEAR": "Where it hires is unclear: verify before applying",
               "INELIGIBLE": "Doesn't hire where you live"}
PREPARED = {"prepared": "Ready", "closed": "Closed: the posting is no longer open", "blocked": "Blocked",
            "manual_review": "Needs your review", "onboarding_needed": "Onboarding needed"}  # App.prepare's outcomes
COVER_LETTERS = {"not_needed": "No Cover letter: this Job doesn't need one",
                 "draft": "Draft: waiting for your approval (only an approved letter is ever sent)",
                 "approved": "Approved: this letter is sent with the application",
                 "dropped": "Dropped: this Job is applied to without a Cover letter",
                 "missing": "The application form requires a Cover letter, and none could be written",
                 "sent": "Sent with the application"}
APPLY_MODES = {"dry_run": "Dry run", "assisted": "Assisted", "auto": "Auto"}
RUN_STATUSES = {"in_progress": "In progress", "finished": "Finished", "failed": "Failed"}


def stage(code: str | None) -> str:
    """A Job's stage in plain words."""
    return STAGES.get(code or "", (code or "unknown").replace("_", " "))


def eligibility(code: str | None) -> str:
    """A Job's Eligibility in plain words."""
    return ELIGIBILITY.get(code or "", "Not checked yet")


def eligibility_evidence(code: str | None, evidence: str | None) -> str:
    """A Job's Eligibility in plain words, with the evidence stored with it (stored as "<CODE>: <evidence>")."""
    said = (evidence or "").removeprefix(f"{code}: ").strip() if code else (evidence or "").strip()
    return f"{eligibility(code)} ({said})" if said and said != code else eligibility(code)


def prepared(status: str) -> str:
    """The outcome of preparing a Job's materials in plain words."""
    return PREPARED.get(status, status.replace("_", " "))


SUBMISSIONS = {"Submitted": "Submitted", "Pending": "Unconfirmed", "Failed": "Not sent (the attempt failed)"}
APPLICATION_STATUSES = {"Applied": "no Response yet", "In Review": "Response: In review",
                        "Assessment": "Response: Assessment", "Interview": "Response: Interview",
                        "Info Requested": "Response: Information requested", "Offer": "Offer",
                        "Rejected": "Closed: Rejected", "Withdrawn": "Closed: Withdrawn by you"}


def application(row) -> str:
    """A Job's Application in plain words: whether its submission was confirmed (and by what), then where it stands."""
    said = SUBMISSIONS.get(row["submission_status"], "Not sent")
    if row["confirmation_evidence"]:
        said += f" ({row['confirmation_evidence']})"
    status = APPLICATION_STATUSES.get(row["current_status"] or "")
    return f"Application: {said}" + (f" · {status}" if status else "")


def cover_letter(code: str) -> str:
    """Where a Job's Cover letter stands, in plain words."""
    return COVER_LETTERS[code]


def apply_mode(code: str | None) -> str:
    """An Apply mode in plain words."""
    return APPLY_MODES.get(code or "", (code or "unknown").replace("_", " ").capitalize())


def run_status(code: str | None) -> str:
    """Whether a Run is in progress, finished or failed, in plain words."""
    return RUN_STATUSES.get(code or "", (code or "unknown").replace("_", " ").capitalize())
