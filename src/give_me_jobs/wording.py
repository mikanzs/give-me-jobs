"""How the tracker's stored codes read to the Candidate (the glossary's words): a Job's stage, its Eligibility, the
outcome of preparing its materials, and a Run's Apply mode and status. The codes stay as they are for storage and the
board; every Candidate-facing line uses these words instead."""
from __future__ import annotations

import functools
from datetime import date, datetime

from . import records
from .filters import eligibility as rules
from .sources import remote_boards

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
HIRING_SYSTEMS = ("greenhouse", "lever", "ashby", "workable", "smartrecruiters")  # whose public job boards Runs read
JOB_SITES = tuple(remote_boards.BOARDS)  # the job sites Runs read, in the order they are read
SOURCES = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "workable": "Workable",
           "smartrecruiters": "SmartRecruiters", "remotive": "Remotive", "remoteok": "Remote OK",
           "himalayas": "Himalayas", "jobicy": "Jobicy", "getonbrd": "Get on Board", "jobspresso": "Jobspresso",
           "productjobsanywhere": "Product Jobs Anywhere", "workingnomads": "Working Nomads",
           "weworkremotely": "We Work Remotely"}  # where a Job was found, by the name the Candidate knows it by
# We Work Remotely is no longer searched (applying through it needs a paid plan); Jobs it found keep its name.
MANUAL_SITES = "Sites the agent can't read"  # the README section that guides the Candidate through them
MANUAL_SITES_GUIDE = "How to use the sites the agent can't read"  # the Preferences sources list's link to it
MANUAL_SITES_ADDRESS = "/guide/sites-the-agent-cant-read"  # where the board serves it
RUN_STATUSES = {"in_progress": "In progress", "finished": "Finished", "failed": "Failed",
                "interrupted": "Interrupted"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def stage(code: str | None) -> str:
    """A Job's stage in plain words."""
    return STAGES.get(code or "", (code or "unknown").replace("_", " "))


def eligibility(code: str | None) -> str:
    """A Job's Eligibility in plain words."""
    return ELIGIBILITY.get(code or "", "Not checked yet")


def eligibility_said(row, now: "rules.Eligibility | None" = None) -> list[str]:
    """The evidence a Job's Eligibility rests on, as every Candidate-facing line words it. When the rules still reach
    the stored verdict, their words now (plain, quoting the posting as written), so evidence stored in older words
    reads the same; otherwise (a verdict the AI gave) the words stored with it. `now`: the rules' Eligibility of the
    posting, when it has already been worked out."""
    code = row["eligibility"]
    if not code:
        return []
    status, said = (now.status, now.evidence + now.notes) if now else _rules_said(
        row["location"], row["workplace"], row["description"])
    if status == code:
        return list(said)
    return records.eligibility_evidence(code, row["eligibility_evidence"])


@functools.lru_cache(maxsize=4096)
def _rules_said(location, workplace, description) -> tuple[str, tuple[str, ...]]:
    """The rules' Eligibility of a posting and the words it rests on, remembered by the posting's text: the board
    words every filtered-out row's on each refresh, and reading a posting takes milliseconds."""
    now = rules.check(location, workplace, description)
    return now.status, tuple(now.evidence + now.notes)


def eligibility_evidence(row) -> str:
    """A Job's Eligibility in plain words, with the evidence it rests on (`gmj show`, a filtered-out card)."""
    said = "; ".join(eligibility_said(row))
    return f"{eligibility(row['eligibility'])} ({said})" if said else eligibility(row["eligibility"])


def prepared(status: str) -> str:
    """The outcome of preparing a Job's materials in plain words."""
    return PREPARED.get(status, status.replace("_", " "))


SUBMISSIONS = {"Submitted": "Submitted", "Pending": "Unconfirmed", "Failed": "Not sent (the attempt failed)"}
APPLICATION_STATUSES = {"Applied": "No Response yet", "Unconfirmed": "Unconfirmed", "In Review": "In review",
                        "Assessment": "Assessment", "Interview": "Interview",
                        "Info Requested": "Information requested", "Offer": "Offer", "Rejected": "Rejected",
                        "Withdrawn": "Withdrawn by you", "Offer Accepted": "Offer accepted",
                        "Offer Declined": "Offer declined"}
"""Where an Application stands (its current status, as the tracker stores it), in the glossary's words: the one map
every Candidate-facing line words a status from."""
RESPONSES = ("In Review", "Assessment", "Interview", "Info Requested")  # a Response neither an Offer nor an ending
ENDINGS = ("Rejected", "Withdrawn", "Offer Accepted", "Offer Declined")  # how a sent Application ended (Closed)


def status(code: str | None) -> str:
    """An Application's status in plain words, on its own ("In review", "Withdrawn by you")."""
    return APPLICATION_STATUSES.get(code or "", (code or "unknown").replace("_", " "))


def status_said(code: str | None) -> str:
    """An Application's status as a line says it: a Response as one, an ending as Closed ("Response: In review",
    "Closed: Rejected")."""
    if code in RESPONSES:
        return f"Response: {status(code)}"
    if code in ENDINGS:
        return f"Closed: {status(code)}"
    return status(code)


def application(row) -> str:
    """A Job's Application in plain words: whether its submission was confirmed (and by what), then where it stands."""
    said = SUBMISSIONS.get(row["submission_status"], "Not sent")
    if row["confirmation_evidence"]:
        said += f" ({row['confirmation_evidence']})"
    code = row["current_status"] or ""
    return f"Application: {said}" + (f" · {status_said(code)}" if code in APPLICATION_STATUSES else "")


def cover_letter(code: str) -> str:
    """Where a Job's Cover letter stands, in plain words."""
    return COVER_LETTERS[code]


def apply_mode(code: str | None) -> str:
    """An Apply mode in plain words."""
    return APPLY_MODES.get(code or "", (code or "unknown").replace("_", " ").capitalize())


def source(code: str | None) -> str:
    """Where a Job was found (a hiring system or a job site), by the name the Candidate knows it by."""
    return SOURCES.get(code or "", (code or "").replace("_", " ").title())


def run_status(code: str | None) -> str:
    """How a Run stands, in plain words: in progress, finished, failed (it stopped on an error) or interrupted (its
    program was cut off before it could end)."""
    return RUN_STATUSES.get(code or "", (code or "unknown").replace("_", " ").capitalize())


def run_refused(run: dict, now: datetime) -> str:
    """Why a Run can't start while `run` is in progress, in plain words."""
    started = moment(datetime.fromisoformat(run["started_at"]), now)
    return f"A Run is already in progress: it started {started}. Wait for it to end, then start another."


def day(d: date) -> str:
    """A day as the board says it everywhere ("12 Nov 2026")."""
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def moment(at: datetime, now: datetime) -> str:
    """A moment in this computer's local time, as the board and the terminal say it: "today at 09:12", "yesterday at
    23:50", "12 Nov 2026 at 09:12"."""
    days = (now.date() - at.date()).days
    said = "today" if days == 0 else "yesterday" if days == 1 else day(at.date())
    return f"{said} at {at:%H:%M}"
