"""How the tracker's stored codes read to the Candidate (the glossary's words): a Job's stage, its Eligibility, and
the outcome of preparing its materials. The codes stay as they are for storage and the board; every Candidate-facing
line uses these words instead."""
from __future__ import annotations

STAGES = {"new": "New (not scored yet)", "qualified": "Qualified", "review": "In the review queue",
          "prepared": "Ready", "blocked": "Blocked", "manual": "Manual (you apply on the employer's site)",
          "applied": "Has an Application", "low_fit": "Low fit", "filtered_out": "Filtered out", "closed": "Closed"}
ELIGIBILITY = {"ELIGIBLE": "Hires where you live", "LIKELY": "Likely hires where you live",
               "UNCLEAR": "Where it hires is unclear: verify before applying",
               "INELIGIBLE": "Doesn't hire where you live"}
PREPARED = {"prepared": "Ready", "closed": "Closed: the posting is no longer open", "blocked": "Blocked",
            "manual_review": "Needs your review", "onboarding_needed": "Onboarding needed"}  # App.prepare's outcomes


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
