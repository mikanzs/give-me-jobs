"""Whether a Job's scores are up to date: each explanation records fingerprints of the inputs it was worked out from,
so a change to any of them is detectable, and the next Run (or `gmj rescore`) works the scores out again.

The inputs, each fingerprinted as a short hash of its content (so reformatting a file changes nothing):
  fact_bank: the Candidate's Fact bank; master_cv: the master CV file (its bytes; "none" when there is no file);
  preferences: the Preferences that shape the Fit score (its weights as scaled, the preferred signals, and the apply,
  review and pre-filter thresholds); answers: the Application answers.
The Fit explanation records {fact_bank, preferences} as its `inputs`; the ATS match explanation records
{fact_bank, master_cv, answers, ats_reading} (its ratings read what the master CV shows of the Fact bank, its
readability check reads the CV file, its Knockout check reads the answers, and ats_reading is the version of how it
reads the AI's ratings, see ATS_READING).
An explanation stored before inputs were recorded counts every one of its inputs as changed.
"""
from __future__ import annotations

import hashlib
import json

from . import ats_match, wording

ATS_READING_INPUT = "ats_reading"  # the input recording the version below
ATS_READING = "2"
"""The version of how the ATS match reads the AI's ratings, recorded as the input `ats_reading`: raised when a change
to that reading means stored matches are worth working out again (2: citations count however the AI wraps them, #5).
An AI match recording another version, or none, is out of date, and only its ATS match is worked out again."""

FIT_INPUTS = ("fact_bank", "preferences")
ATS_INPUTS = ("fact_bank", "master_cv", "answers", ATS_READING_INPUT)
INPUTS = ("fact_bank", "master_cv", "answers", "preferences", ATS_READING_INPUT)  # the order changes are reported in
RESCORED_FROM = {"fact_bank", "master_cv", "preferences"}  # a change here works the scores out again, not only checks
PAST_QUALIFIED = ("prepared", "blocked", "manual")  # stages a qualified Job moves on to before it is applied to
RESCORED = ("qualified", "review", "low_fit", *PAST_QUALIFIED)  # the stages whose scores are kept up to date
PAST_APPLYING = ("applied", "closed")  # a Job here keeps the scores it was applied or closed with


def fingerprint(value) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def current(settings, fit_prefs) -> dict[str, str]:
    """The fingerprints of the inputs as they are now."""
    t = settings.thresholds
    preferences = {"weights": fit_prefs.weights, "preferred_signals": list(fit_prefs.preferred_signals),
                   "apply_threshold": t.apply, "review_threshold": t.review, "heuristic_prefilter": t.prefilter}
    cv = settings.path("master_cv")
    master_cv = hashlib.sha256(cv.read_bytes()).hexdigest()[:16] if cv.is_file() else "none"
    return {"fact_bank": fingerprint(settings.profile), "master_cv": master_cv, "answers": fingerprint(settings.answers),
            "preferences": fingerprint(preferences), ATS_READING_INPUT: ATS_READING}


def recorded(now: dict[str, str], names: tuple[str, ...]) -> dict[str, str]:
    """The `inputs` an explanation worked out now records."""
    return {k: now[k] for k in names}


def changed(row, now: dict[str, str]) -> list[str]:
    """The inputs that changed since the Job's scores were worked out: none for a Job never scored, all of the Fit
    score's for one scored before its explanation was stored."""
    found = set(FIT_INPUTS) if row["fit_score"] is not None and not row["fit_explanation"] else set()
    for column, names in (("fit_explanation", FIT_INPUTS), ("ats_explanation", ATS_INPUTS)):
        if not row[column]:
            continue
        explanation = json.loads(row[column])
        if column == "ats_explanation" and ats_match.is_rough(explanation):
            names = tuple(k for k in names if k != ATS_READING_INPUT)  # a rough estimate never reads the AI's ratings
        inputs = explanation.get("inputs") or {}
        found |= {k for k in names if inputs.get(k) != now[k]}
    return [k for k in INPUTS if k in found]


INPUT_WORDS = {"fact_bank": "your Fact bank", "master_cv": "your master CV", "answers": "your Application answers",
               "preferences": "your Preferences", ATS_READING_INPUT: "the way the ATS match is worked out"}


def out_of_date(row, names: list[str]) -> str | None:
    """In plain words, for `gmj show`: that a Job's scores predate a change to these inputs, and what happens next.
    A change in how the ATS match is worked out is said only while the Job's scores are kept up to date: it is no
    change of the Candidate's, so a Job keeping its scores (applied, closed) isn't marked by it."""
    if row["stage"] not in RESCORED:
        names = [k for k in names if k != ATS_READING_INPUT]
    if not names:
        return None
    words = [INPUT_WORDS[k] for k in names]
    what = ", ".join(words[:-1]) + " and " + words[-1] if len(words) > 1 else words[0]
    if row["stage"] in RESCORED:
        return (f"Out of date: these scores were worked out before {what} changed. The next Run works them out "
                f"again, or now: gmj rescore {row['uid'][:8]}")
    return (f"These scores were worked out before {what} changed; they are kept as they were, as "
            f"{kept_why(row['stage'])}.")


KEPT_WORDS = {"applied": "an Application was made for this Job", "closed": "this Job is closed",
              "filtered_out": "this Job was filtered out"}


def kept_why(stage: str) -> str:
    """Why a Job at this stage keeps the scores it has, in plain words."""
    return KEPT_WORDS.get(stage, f"this Job is {wording.stage(stage).lower()}")
