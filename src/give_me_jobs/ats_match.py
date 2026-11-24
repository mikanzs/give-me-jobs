"""The ATS match: how well one CV would read to the employer's applicant tracking system for one Job. Always an
estimate (±10), never the employer's score, and never blended with the Fit score.

The headline is requirement coverage, Workable's published formula: the posting's Must-haves weigh 2 and its
Nice-to-haves 1, a partly met requirement earns half, and unknowns count as not met but give an "up to" value. The
tier follows Workday HiredScore's logic (A-D).

Without an AI (or when it can't read the posting) the number is a rough estimate instead: the share of the
keyword taxonomy's terms in the posting that the Fact bank also has, with the same weights (a term in the
posting's requirements section counts 2, any other 1), each term counted once, and no tier.

An ATS match explanation (stored as JSON in `jobs.ats_explanation`):
  percent and up_to (whole numbers; equal when nothing is unknown), points and out_of (the formula's sums), tier
  (A-D, None for a rough estimate), method (ai | rough), label (what the Candidate reads next to the number),
  caveats (what it is not and cannot know), posting_hash;
  requirements: kind (must_have | nice_to_have), skill (canonical), quote (the posting's own words; empty for a
  rough estimate), rating (met | partly_met | not_met | unknown) and evidence (the Fact bank bullet ids behind it).
  checks: the Knockout, title & seniority and CV readability checks, kept apart from the percent (see checks.py).
  inputs: fingerprints of the Fact bank and the Application answers it was worked out from (see freshness.py).
  tailoring (once the CV has been assessed for the Job): decision (READY | LIGHT_OPTIMIZATION | CUSTOM_CV |
  MANUAL_REVIEW, stored codes the Candidate reads only in plain words), reasons (plain words), surface (the
  Must-haves the Fact bank proves but the master CV doesn't name), before (the master CV's percent), after (the
  Tailored CV's percent, None until one is built and matched, and for a CV used as it is), tailored (the Tailored
  CV's percent, up_to, points, out_of, tier and rated requirements, worked out the same way), cv (the Tailored CV's
  file name) and note (why there is no "after" value, when there should be one).
  system: the employer's applicant tracking system and the ATS model that applies to it: its native label, what it
  reads, its file limits, tips, verification status and research citations (see ats_models.py). It never changes
  the percent.
Keys are stable for storage and the board; only labels, skills, quotes and caveats are shown to the Candidate.
"""
from __future__ import annotations

import hashlib
import json
import math

from .ats_models import render_system
from .checks import render_checks
from .profile import Profile, Taxonomy, jd_keywords
from .textutil import contains_term, fold

KINDS = {"must_have": 2, "nice_to_have": 1}  # a requirement's weight in the formula
TAILORED = ("percent", "up_to", "tier", "points", "out_of", "requirements")  # kept of a Tailored CV's match
CREDIT = {"met": 1.0, "partly_met": 0.5, "not_met": 0.0, "unknown": 0.0}
LABELS = {"ai": "Estimate (±10)", "rough": "Rough estimate (no AI)"}
NOT_REQUIREMENTS = ("languages", "company_signals")  # taxonomy categories a rough estimate leaves out
NOT_THE_EMPLOYERS = ("An estimate (±10), not the employer's score: each employer sets up its system its own way, "
                     "and many don't score candidates at all.")
NO_REJECTION = ("A low number doesn't mean rejection: recruiters still read applications, and automatic "
                "rejections usually come from knockout questions, not from a match score.")
METHOD_CAVEATS = {
    "ai": "The AI read the posting's requirements and rated each against your Fact bank; only a rating backed by "
          "a Fact bank bullet earns credit, and the AI can still be wrong.",
    "rough": "Rough estimate (no AI): it counts the keyword list's terms in the posting that your Fact bank also "
             "has; it can't tell what the employer requires or how well you meet it.",
}


def posting_hash(text: str) -> str:
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()


EXTRACT_SYSTEM = """You read a job posting and list the requirements it states for candidates.
For each requirement give:
- kind: "must_have" if the posting states it as required, "nice_to_have" if it is preferred, a plus or a bonus;
- skill: a short canonical name for it (prefer one of the names listed, when one fits);
- quote: the posting's own words for it, copied exactly.
List each skill once. Leave out responsibilities, benefits and anything about the company."""

EXTRACT_USER = """Canonical names: {names}

<job_posting>
Title: {title}
{posting}
</job_posting>

Return JSON: {{"requirements": [{{"kind": "must_have" | "nice_to_have", "skill": str, "quote": str}}, ...]}}"""


def canonical(skill: str, tax: Taxonomy) -> str:
    """The keyword taxonomy's name for a skill, so synonyms collapse: an exact name or synonym first, else the one
    taxonomy term the wording contains. A skill the taxonomy doesn't know keeps its own name."""
    f = fold(skill)
    for _, canon, variants in tax.terms:
        if f in {fold(v) for v in variants}:
            return canon
    found = tax.find(skill)
    return next(iter(found)) if len(found) == 1 else skill


def extract_requirements(llm, title: str, posting: str, tax: Taxonomy) -> list[dict]:
    """The posting's requirements as the AI reads them, one per canonical skill: a skill named again (in any
    wording) adds nothing, except that a Nice-to-have the posting also requires becomes a Must-have."""
    names = ", ".join(canon for _, canon, _ in tax.terms)
    data = llm.complete_json(EXTRACT_SYSTEM, EXTRACT_USER.format(names=names, title=title, posting=posting[:14000]))
    in_posting = _words(f"{title}\n{posting}")
    by_skill: dict[str, dict] = {}
    for item in data.get("requirements") or []:
        if not isinstance(item, dict) or str(item.get("kind")) not in KINDS:
            continue
        quote = str(item.get("quote") or "").strip().strip("\"'“”")
        if not quote or _words(quote) not in in_posting:  # guard: only the posting's own words count
            continue
        skill = canonical(str(item.get("skill") or "").strip(), tax)
        if skill in by_skill:
            if item["kind"] == "must_have":
                by_skill[skill]["kind"] = "must_have"
            continue
        by_skill[skill] = {"kind": item["kind"], "skill": skill, "quote": quote}
    return list(by_skill.values())


def _words(text: str) -> str:
    """Text compared case-, accent- and spacing-insensitively."""
    return " ".join(fold(text).split())


RATE_SYSTEM = """You rate how well a candidate's Fact bank meets each requirement of a job posting.
For each requirement give a rating: "met", "partly_met", "not_met", or "unknown" when the Fact bank neither shows
nor rules it out. In bullet_ids cite the ids (in square brackets before each bullet) of the Fact bank bullets that
show it. Only credit what the Fact bank shows."""

RATE_USER = """<candidate_profile>
{profile}
</candidate_profile>

<requirements>
{requirements}
</requirements>

Return JSON: {{"ratings": [{{"skill": str, "rating": "met" | "partly_met" | "not_met" | "unknown",
  "bullet_ids": [str]}}, ...]}}"""


def rate(llm, requirements: list[dict], profile: Profile, cv: dict | None = None) -> list[dict]:
    """Each requirement with the AI's rating against the Fact bank and the bullet ids it cites. With `cv`, a
    Tailored CV (in cv.tailor's shape), the AI reads that CV instead, and a rating may cite only the bullets it holds."""
    data = llm.complete_json(RATE_SYSTEM, RATE_USER.format(profile=profile.condensed() if cv is None else
                                                           _cv_reading(cv, profile),
                                                           requirements=json.dumps(requirements, ensure_ascii=False)))
    by_skill = {}
    for item in data.get("ratings") or []:
        if isinstance(item, dict):
            by_skill.setdefault(canonical(str(item.get("skill") or "").strip(), profile.tax), item)
    bullets = {b.id for b in profile.bullets} if cv is None else set(_cv_bullets(cv))
    out = []
    for r in requirements:
        item = by_skill.get(r["skill"], {})
        rating = str(item.get("rating")) if str(item.get("rating")) in CREDIT else "unknown"
        evidence = [str(i) for i in item.get("bullet_ids") or []]
        # guard: evidence the Fact bank doesn't hold, or credit with no evidence, earns nothing
        if any(i not in bullets for i in evidence) or (CREDIT[rating] and not evidence):
            rating = "unknown"
        out.append({**r, "rating": rating, "evidence": [] if rating == "unknown" else evidence})
    return out


def _whole(x: float) -> int:
    return math.floor(x + 0.5)


def tier(requirements: list[dict]) -> str:
    """A: every Must-have met and more than half the Nice-to-haves; B: every Must-have met; C: more than half the
    Must-haves met; D: otherwise. Only a fully met requirement counts as met here."""
    must = [r for r in requirements if r["kind"] == "must_have"]
    nice = [r for r in requirements if r["kind"] == "nice_to_have"]
    must_met = sum(r["rating"] == "met" for r in must)
    nice_met = sum(r["rating"] == "met" for r in nice)
    if must_met == len(must):
        return "A" if 2 * nice_met > len(nice) else "B"
    return "C" if 2 * must_met > len(must) else "D"


def explain(requirements: list[dict], method: str, posting: str, notes: list[str] = ()) -> dict:
    """The ATS match explanation for rated requirements; `notes` say why it fell back to a rough estimate."""
    out_of = sum(KINDS[r["kind"]] for r in requirements)
    points = sum(KINDS[r["kind"]] * CREDIT[r["rating"]] for r in requirements)
    unknown = sum(KINDS[r["kind"]] for r in requirements if r["rating"] == "unknown")
    return {"percent": _whole(100 * points / out_of), "up_to": _whole(100 * (points + unknown) / out_of),
            "points": points, "out_of": out_of, "tier": tier(requirements) if method == "ai" else None,
            "method": method, "label": LABELS[method], "requirements": requirements,
            "caveats": [*notes, METHOD_CAVEATS[method], NOT_THE_EMPLOYERS, NO_REJECTION],
            "posting_hash": posting_hash(posting)}


def rough(posting: str, profile: Profile, tax: Taxonomy, notes: list[str] = (), cv: dict | None = None) -> dict | None:
    """The rough estimate (no AI): the posting's taxonomy terms, each once, met when the Fact bank has it. None when
    the posting holds no term at all. With `cv`, a Tailored CV, a term is met only when that CV names it."""
    terms = {k: v for k, v in jd_keywords(tax, posting).items() if v["category"] not in NOT_REQUIREMENTS}
    words = None if cv is None else fold(_cv_words(cv))
    requirements = []
    for skill, v in sorted(terms.items(), key=lambda kv: not kv[1]["required"]):
        met = profile.has(skill) if cv is None else any(contains_term(words, x) for x in tax.variants(skill))
        requirements.append({"kind": "must_have" if v["required"] else "nice_to_have", "skill": skill, "quote": "",
                             "rating": "met" if met else "not_met",
                             "evidence": _bullets_with(skill, profile, cv) if met else []})
    return explain(requirements, "rough", posting, notes) if requirements else None


def _bullets_with(skill: str, profile: Profile, cv: dict | None = None) -> list[str]:
    """The bullets that name a skill (in any of its wordings), and those its verified equivalent cites: the Fact
    bank's, or only those a Tailored CV holds."""
    variants = profile.tax.variants(skill)
    bullets = {b.id: b.text for b in profile.bullets} if cv is None else _cv_bullets(cv)
    ids = [i for i, text in bullets.items() if any(contains_term(fold(text), v) for v in variants)]
    return list(dict.fromkeys(ids + [i for i in profile.verified.get(skill, []) if i in bullets]))


def _cv_bullets(cv: dict) -> dict[str, str]:
    """A Tailored CV's bullets by the id of the Fact bank bullet each one comes from."""
    return {i: text for exp in cv["experience"] for role in exp["roles"]
            for i, text in zip(role["bullet_ids"], role["bullets"])}


def _cv_skills(cv: dict) -> list[str]:
    return [s for group in (cv.get("skills") or {}).values() for s in group]


def _cv_words(cv: dict) -> str:
    """Everything a Tailored CV says, as one text."""
    parts = [cv.get("headline") or "", cv.get("summary") or "",
             *(exp.get("blurb") or "" for exp in cv["experience"]),
             *(role["title"] for exp in cv["experience"] for role in exp["roles"]), *_cv_bullets(cv).values(),
             *_cv_skills(cv), *(c["name"] for c in cv.get("certifications") or []),
             *(e.get("degree") or "" for e in cv.get("education") or []),
             *(f"{k} {v}" for k, v in (cv.get("languages") or {}).items())]
    return "\n".join(p for p in parts if p)


def _cv_reading(cv: dict, profile: Profile) -> str:
    """A Tailored CV laid out for the AI the way the condensed Fact bank is, each bullet after its id."""
    contact = cv.get("contact") or {}
    lines = [f"Name: {contact.get('full_name', '')} — {cv.get('headline') or ''}",
             f"Based in: {contact.get('location')}. Years in product management: {profile.years_pm}.",
             "Summary: " + (cv.get("summary") or "").strip(), "Experience:"]
    for exp in cv["experience"]:
        for role in exp["roles"]:
            lines.append(f"- {role['title']} @ {exp['company']} ({role['start']} – {role['end']})")
            lines += [f"    [{i}] {text}" for i, text in zip(role["bullet_ids"], role["bullets"])]
    lines += ["Skills: " + "; ".join(_cv_skills(cv)),
              "Certifications: " + "; ".join(c["name"] for c in cv.get("certifications") or []),
              "Education: " + "; ".join(f"{e.get('degree', '')}, {e.get('institution', '')}"
                                        for e in cv.get("education") or []),
              "Languages: " + ", ".join(f"{k} ({v})" for k, v in (cv.get("languages") or {}).items())]
    return "\n".join(lines)


def ats_of(row) -> dict | None:
    """The ATS match stored with a tracker row, or None when the Job has none."""
    return json.loads(row["ats_explanation"]) if row["ats_explanation"] else None


RATING_WORDS = {"met": "met", "partly_met": "partly met", "not_met": "not met", "unknown": "unknown"}
MARKS = {"met": "+", "partly_met": "~", "not_met": "-", "unknown": "?"}
KIND_WORDS = {"must_have": "Must-haves", "nice_to_have": "Nice-to-haves"}
ROUGH_WORDS = {"must_have": "From the posting's requirements", "nice_to_have": "Elsewhere in the posting"}
HOW = {
    "ai": "each Must-have counts 2 points and each Nice-to-have 1; partly met earns half, and an unknown earns "
          "nothing until your Fact bank shows it",
    "rough": "a keyword from the posting's requirements counts 2 points and any other keyword 1, each once, "
             "earned when your Fact bank has it",
}


def _points(n: float) -> str:
    return f"{n:g}"


def headline(ats: dict) -> str:
    """The number as the Candidate reads it everywhere: percent, the "up to" value, the tier, and the label."""
    up_to = f", up to {ats['up_to']}% if the unknowns are met" if ats["up_to"] != ats["percent"] else ""
    tier_part = f" · Tier {ats['tier']}" if ats["tier"] else ""
    return f"{ats['percent']}%{up_to}{tier_part} · {ats['label']}"


def _requirement(r: dict) -> str:
    quote = f' — "{r["quote"]}"' if r["quote"] else ""
    evidence = f" (Fact bank: {', '.join(r['evidence'])})" if r["evidence"] else ""
    return f"    {MARKS[r['rating']]} {r['skill']}: {RATING_WORDS[r['rating']]}{quote}{evidence}"


def tailoring_lines(ats: dict) -> list[str]:
    """The match before → after tailoring, and which requirements read differently on the Tailored CV. Nothing
    until a Tailored CV has been matched (a CV used as it is has no "after")."""
    t = ats.get("tailoring") or {}
    if t.get("after") is None:
        return [f"  Before → after tailoring: {t['before']}% → no value yet. {t['note']}"] if t.get("note") else []
    tailored = t["tailored"]
    tiers = f" · Tier {ats['tier']} → {tailored['tier']}" if ats["tier"] and tailored["tier"] else ""
    before = {r["skill"]: r["rating"] for r in ats["requirements"]}
    changed = [f"{r['skill']} {RATING_WORDS[before[r['skill']]]} → {RATING_WORDS[r['rating']]}"
               for r in tailored["requirements"] if before.get(r["skill"], r["rating"]) != r["rating"]]
    return [f"  Before → after tailoring: {t['before']}% → {t['after']}%{tiers}",
            *(["    On the Tailored CV: " + "; ".join(changed)] if changed else [])]


def render_ats(ats: dict) -> list[str]:
    """The ATS match as plain-word lines, for `gmj show`."""
    lines = [f"ATS match: {headline(ats)}", *tailoring_lines(ats)]
    for kind in KINDS:
        group = [r for r in ats["requirements"] if r["kind"] == kind]
        if not group:
            continue
        if ats["method"] == "rough":
            found = [r["skill"] for r in group if r["rating"] == "met"]
            missing = [r["skill"] for r in group if r["rating"] != "met"]
            lines += [f"  {ROUGH_WORDS[kind]}, in your Fact bank: {', '.join(found)}" if found else None,
                      f"  {ROUGH_WORDS[kind]}, not in your Fact bank: {', '.join(missing)}" if missing else None]
            continue
        met = sum(r["rating"] == "met" for r in group)
        lines += [f"  {KIND_WORDS[kind]} ({met} of {len(group)} met):", *(_requirement(r) for r in group)]
    lines += [f"  How it's calculated: {HOW[ats['method']]}; {_points(ats['points'])} of {ats['out_of']} points.",
              *render_system(ats.get("system"), ats["method"]),
              "  Keep in mind:", *(f"    · {c}" for c in ats["caveats"]), *render_checks(ats.get("checks"))]
    return [line for line in lines if line is not None]
