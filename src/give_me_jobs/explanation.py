"""Score explanations: one structured shape per Job, stored with it in the tracker. The CLI, the daily report and the
board all render from it, so every place tells the same story.

A Fit explanation (stored as JSON in `jobs.fit_explanation`):
  total; band (excellent | strong | possible | low); method (rules | ai); caveats (what the score cannot know);
  components: key, label, weight, points, found and lacking (plain-word notes on what earned or cost points);
  strengths and lacking: the top items, each {component, text}, derived from the components (and unmet
  must-haves) the same way on both scoring paths. A must-have item has component None.
Keys are stable for storage and the board; only labels and texts are ever shown to the Candidate.
Later additions extend this shape without changing it: evidence pairs on components and strengths, gaps with their
kind, and an ATS match explanation stored alongside in its own column.
"""
from __future__ import annotations

import json

from .scoring import LABELS, Fit

WEIGHTS_BEFORE_PREFERENCES = {  # the weights every Job was scored with before they became Preferences
    "pm_responsibilities": 25, "experience_seniority": 20, "technical_domain": 20, "ai_data_software": 15,
    "company_strategy": 10, "language_collaboration": 10,
}
METHODS = {"heuristic": "rules", "llm": "ai"}  # the tracker's fit_method -> the explanation's method
CANNOT_KNOW = "It can't know the recruiter's judgement, who else applied, or whether someone was referred."
METHOD_CAVEATS = {
    "rules": "Rules-based scoring counts keywords from the keyword list in the posting and your CV; "
             "it doesn't understand context the way a person does.",
    "ai": "AI scoring is the AI's judgement of the posting against your Fact bank; it can be wrong.",
}


def band(total: int, apply_t: int, review_t: int) -> str:
    if total >= 85:
        return "excellent"
    if total >= apply_t:
        return "strong"
    if total >= review_t:
        return "possible"
    return "low"


STRONG_SHARE = 0.75  # a component earning at least this share of its weight can be a strength
WEAK_SHARE = 0.5     # one earning less is lacking, even when nothing specific was noted
TOP = 3              # strengths and lacking items kept at the top of the explanation


def _points(n: float) -> str:
    return f"{n:g}"


def _strengths(components: list[dict]) -> list[dict]:
    """The components that earned the most points, among those earning most of their weight."""
    strong = [c for c in components if c["weight"] and c["points"] / c["weight"] >= STRONG_SHARE]
    out = []
    for c in sorted(strong, key=lambda c: -c["points"]):
        why = "; ".join(c["found"]) or f"{_points(c['points'])} of {c['weight']} points"
        out.append({"component": c["key"], "text": f"{c['label']}: {why}"})
    return out[:TOP]


def _lacking(components: list[dict], unmet_must_haves: list[str]) -> list[dict]:
    """Unmet must-haves first, then what cost the most points: each noted shortfall, and any component earning
    under half its weight."""
    out = [{"component": None, "text": f"A must-have you don't meet: {m}"} for m in unmet_must_haves]
    for c in sorted(components, key=lambda c: -(c["weight"] - c["points"])):
        notes = c["lacking"] or ([f"only {_points(c['points'])} of {c['weight']} points"]
                                 if c["points"] < WEAK_SHARE * c["weight"] else [])
        out += [{"component": c["key"], "text": f"{c['label']}: {note}"} for note in notes]
    return out[:TOP]


def build_fit(fit: Fit, apply_t: int, review_t: int) -> dict:
    """The Fit explanation for a freshly scored Job. Strengths and lacking items are derived from the components
    alone, so the rules-based and the AI-scored paths read the same."""
    method = METHODS.get(fit.method, fit.method)
    components = [{"key": k, "label": LABELS[k], "weight": w, "points": round(float(fit.parts.get(k, 0.0)), 1),
                   "found": list(fit.found.get(k, [])), "lacking": list(fit.lacking.get(k, []))}
                  for k, w in fit.weights.items()]
    return {"total": fit.total, "band": band(fit.total, apply_t, review_t), "method": method,
            "components": components, "strengths": _strengths(components), "lacking": _lacking(components, fit.unmet_mandatory),
            "caveats": [METHOD_CAVEATS[method], *fit.caveats, CANNOT_KNOW]}


BANDS = {"excellent": "Excellent", "strong": "Strong", "possible": "Possible", "low": "Low"}
METHOD_WORDS = {"rules": "rules-based scoring", "ai": "AI scoring"}


def headline(fit: dict) -> str:
    return f"{fit['total']}/100 · {BANDS[fit['band']]} ({METHOD_WORDS[fit['method']]})"


def render_fit(fit: dict) -> list[str]:
    """The Fit explanation as plain-word lines, for `gmj show`."""
    width = max(len(c["label"]) for c in fit["components"])
    lines = [f"Fit score: {headline(fit)}",
             "  Strengths:" if fit["strengths"] else "  Strengths: none stood out",
             *(f"    + {s['text']}" for s in fit["strengths"]),
             "  Lacking:" if fit["lacking"] else "  Lacking: nothing stood out",
             *(f"    - {x['text']}" for x in fit["lacking"]),
             "  How the score adds up:",
             *(f"    {c['label']:<{width}}  {_points(c['points'])} of {c['weight']} points" for c in fit["components"]),
             "  Keep in mind:",
             *(f"    · {c}" for c in fit["caveats"])]
    return lines


def fit_of(row, apply_t: int = 75, review_t: int = 65) -> dict | None:
    """The Fit explanation stored with a tracker row, or None when the Job was never scored.

    A Job scored before explanations existed gets one derived from its stored score and breakdown (the thresholds
    give its band) and the weights of that time; it has no per-component notes until it is scored again."""
    if row["fit_explanation"]:
        return json.loads(row["fit_explanation"])
    if row["fit_score"] is None or not row["fit_breakdown"]:
        return None
    unmet = json.loads(row["fit_reasons"]).get("unmet_mandatory", []) if row["fit_reasons"] else []
    fit = Fit(total=row["fit_score"], parts=json.loads(row["fit_breakdown"]), method=row["fit_method"] or "heuristic",
              unmet_mandatory=unmet, weights=WEIGHTS_BEFORE_PREFERENCES)
    return build_fit(fit, apply_t, review_t)
