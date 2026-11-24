"""Whether a Job's scores are up to date: each explanation records fingerprints of the inputs it was worked out from,
so a change to any of them is detectable, and the next Run (or `gmj rescore`) works the scores out again.

The inputs, each fingerprinted as a short hash of its content (so reformatting a file changes nothing):
  fact_bank: the Candidate's Fact bank; preferences: the Preferences that shape the Fit score (its weights as scaled,
  the preferred signals, and the apply, review and pre-filter thresholds); answers: the Application answers.
The Fit explanation records {fact_bank, preferences} as its `inputs`; the ATS match explanation records
{fact_bank, answers} (its ratings read the Fact bank; its Knockout check reads the answers).
An explanation stored before inputs were recorded counts every one of its inputs as changed.
"""
from __future__ import annotations

import hashlib
import json

FIT_INPUTS = ("fact_bank", "preferences")
ATS_INPUTS = ("fact_bank", "answers")
INPUTS = ("fact_bank", "answers", "preferences")  # the order changes are reported in
THRESHOLDS = {"apply_threshold": 75, "review_threshold": 65, "heuristic_prefilter": 45}  # (with their defaults)
PAST_QUALIFIED = ("prepared", "blocked", "manual")  # stages a qualified Job moves on to before it is applied to
RESCORED = ("qualified", "review", "low_fit", *PAST_QUALIFIED)  # the stages whose scores are kept up to date
PAST_APPLYING = ("applied", "closed")  # a Job here keeps the scores it was applied or closed with


def fingerprint(value) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def current(settings, fit_prefs) -> dict[str, str]:
    """The fingerprints of the inputs as they are now."""
    preferences = {"weights": fit_prefs.weights, "preferred_signals": list(fit_prefs.preferred_signals),
                   **{k: int(settings.get(f"scoring.{k}", default)) for k, default in THRESHOLDS.items()}}
    return {"fact_bank": fingerprint(settings.profile), "answers": fingerprint(settings.answers),
            "preferences": fingerprint(preferences)}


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
        inputs = json.loads(row[column]).get("inputs") or {}
        found |= {k for k in names if inputs.get(k) != now[k]}
    return [k for k in INPUTS if k in found]


INPUT_WORDS = {"fact_bank": "your Fact bank", "answers": "your Application answers", "preferences": "your Preferences"}


def out_of_date(row, names: list[str]) -> str | None:
    """In plain words, for `gmj show`: that a Job's scores predate a change to these inputs, and what happens next."""
    if not names:
        return None
    words = [INPUT_WORDS[k] for k in names]
    what = ", ".join(words[:-1]) + " and " + words[-1] if len(words) > 1 else words[0]
    if row["stage"] in RESCORED:
        return (f"Out of date: these scores were worked out before {what} changed. The next Run works them out "
                f"again, or now: gmj rescore {row['uid'][:8]}")
    why = KEPT_WORDS.get(row["stage"], f"this Job is {row['stage'].replace('_', ' ')}")
    return f"These scores were worked out before {what} changed; they are kept as they were, as {why}."


KEPT_WORDS = {"applied": "you applied to this Job", "closed": "this Job is closed",
              "filtered_out": "this Job was filtered out"}
