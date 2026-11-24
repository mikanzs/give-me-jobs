"""Score explanations: one structured shape per Job, stored with it in the tracker. The CLI, the daily report and the
board all render from it, so every place tells the same story.

A Fit explanation (stored as JSON in `jobs.fit_explanation`):
  total; band (excellent | strong | possible | low); method (rules | ai); caveats (what the score cannot know);
  components: key, label, weight, points, found and lacking (plain-word notes on what earned or cost points);
  components also carry evidence: {quote, bullet_id} pairs, the posting's words next to the Fact bank bullet
  proving them (see evidence.py);
  strengths and lacking: the top items, each {component, text}, derived from the components (and unmet
  must-haves) the same way on both scoring paths. A must-have item has component None. Strengths carry their
  component's evidence;
  gaps: {term, kind}, what the posting asks for that no bullet proves; kind is not_in_cv (the Fact bank never
  names it) or unproven (it names it, as a skill or an empty equivalents list, without proof).
  inputs: fingerprints of the Fact bank and the Preferences it was worked out from (see freshness.py).
Keys are stable for storage and the board; only labels and texts are ever shown to the Candidate.
Later additions extend this shape without changing it, such as an ATS match explanation stored alongside in its own
column.
"""
from __future__ import annotations

import json

from .evidence import verbatim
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
        out.append({"component": c["key"], "text": f"{c['label']}: {why}", "evidence": list(c["evidence"])})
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
                   "found": list(fit.found.get(k, [])), "lacking": list(fit.lacking.get(k, [])),
                   "evidence": list(fit.evidence.get(k, []))}
                  for k, w in fit.weights.items()]
    return {"total": fit.total, "band": band(fit.total, apply_t, review_t), "method": method,
            "components": components, "strengths": _strengths(components), "lacking": _lacking(components, fit.unmet_mandatory),
            "gaps": list(fit.gaps), "caveats": [METHOD_CAVEATS[method], *fit.caveats, CANNOT_KNOW]}


BANDS = {"excellent": "Excellent", "strong": "Strong", "possible": "Possible", "low": "Low"}
METHOD_WORDS = {"rules": "rules-based scoring", "ai": "AI scoring"}


def headline(fit: dict) -> str:
    return f"{fit['total']}/100 · {BANDS[fit['band']]} ({METHOD_WORDS[fit['method']]})"


GAP_WORDS = {"not_in_cv": "Not in your CV", "unproven": "You may have it, but your Fact bank doesn't prove it"}


def _evidence(pairs: list[dict], bullets: dict[str, str] | None) -> list[str]:
    """Each pair as the posting's words over the Fact bank bullet; a bullet no longer in the Fact bank isn't shown."""
    lines = []
    for p in pairs:
        if bullets is not None and p["bullet_id"] not in bullets:
            continue
        text = f': "{bullets[p["bullet_id"]]}"' if bullets else ""
        lines += [f'        The posting: "{p["quote"]}"', f"        Your Fact bank ({p['bullet_id']}){text}"]
    return lines


def _gaps(gaps: list[dict]) -> list[str]:
    terms = {kind: [g["term"] for g in gaps if g["kind"] == kind] for kind in GAP_WORDS}
    return [f"    {GAP_WORDS[kind]}: {', '.join(names)}" for kind, names in terms.items() if names]


def render_fit(fit: dict, bullets: dict[str, str] | None = None) -> list[str]:
    """The Fit explanation as plain-word lines, for `gmj show`. `bullets` (id -> text) shows the Fact bank's words
    next to each quote from the posting."""
    width = max(len(c["label"]) for c in fit["components"])
    gaps = fit.get("gaps") or []
    lines = [f"Fit score: {headline(fit)}",
             "  Strengths:" if fit["strengths"] else "  Strengths: none stood out",
             *(line for s in fit["strengths"]
               for line in [f"    + {s['text']}", *_evidence(s.get("evidence") or [], bullets)]),
             "  Lacking:" if fit["lacking"] else "  Lacking: nothing stood out",
             *(f"    - {x['text']}" for x in fit["lacking"]),
             *(["  Gaps:", *_gaps(gaps)] if gaps else []),
             "  How the score adds up:",
             *(f"    {c['label']:<{width}}  {_points(c['points'])} of {c['weight']} points" for c in fit["components"]),
             "  Keep in mind:",
             *(f"    · {c}" for c in fit["caveats"])]
    return lines


def fit_of(row, apply_t: int = 75, review_t: int = 65) -> dict | None:
    """The Fit explanation stored with a tracker row, or None when the Job was never scored.

    A Job scored before explanations existed gets one derived from its stored score and breakdown (the thresholds
    give its band) and the weights of that time; it has no per-component notes until it is scored again. Evidence
    whose quote the posting no longer contains is left out."""
    if row["fit_explanation"]:
        fit = json.loads(row["fit_explanation"])
        for item in [*fit["components"], *fit["strengths"]]:
            item["evidence"] = [p for p in item.get("evidence") or [] if verbatim(p["quote"], row["description"])]
        fit.setdefault("gaps", [])
        return fit
    if row["fit_score"] is None or not row["fit_breakdown"]:
        return None
    unmet = json.loads(row["fit_reasons"]).get("unmet_mandatory", []) if row["fit_reasons"] else []
    fit = Fit(total=row["fit_score"], parts=json.loads(row["fit_breakdown"]), method=row["fit_method"] or "heuristic",
              unmet_mandatory=unmet, weights=WEIGHTS_BEFORE_PREFERENCES)
    return build_fit(fit, apply_t, review_t)
