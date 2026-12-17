"""The ATS match: how well one CV would read to the employer's applicant tracking system for one Job. Always an
estimate (±10), never the employer's score, and never blended with the Fit score.

The headline is requirement coverage, Workable's published formula: the posting's Must-haves weigh 2 and its
Nice-to-haves 1, a partly met requirement earns half, and unknowns count as not met but give an "up to" value. The
tier follows Workday HiredScore's logic (A-D). It rates what the master CV shows, as an employer's system reads the
CV, not the Fact bank; what only the Fact bank proves "could be surfaced by tailoring", and a Tailored CV is rated
the same way for the "after" value.

Without an AI (or when it can't read the posting) the number is a rough estimate instead: the share of the
keyword taxonomy's terms in the posting that the CV names, with the same weights (a term in the posting's
requirements section counts 2, any other 1), each term counted once, and no tier.

An ATS match explanation (stored as JSON in `jobs.ats_explanation`):
  percent and up_to (whole numbers; equal when nothing is unknown), points and out_of (the formula's sums), tier
  (A-D, None for a rough estimate), method (ai | rough), label (what the Candidate reads next to the number),
  caveats (what it is not and cannot know), posting_hash;
  requirements: kind (must_have | nice_to_have), skill (canonical), quote (the posting's own words; empty for a
  rough estimate), rating (met | partly_met | not_met | unknown: how the CV shows it), evidence (what in the CV
  backs the rating: bullet ids, and "language:", "education:" or "certification:" references to Fact bank entries),
  proof (the Fact bank references proving the skill) and surface (true when the Fact bank proves what the CV doesn't
  show: a Tailored CV could surface it truthfully).
  checks: the Knockout, title & seniority and CV readability checks, kept apart from the percent (see checks.py).
  inputs: fingerprints of the Fact bank, the master CV file and the Application answers it was worked out from, and
  the version of how it reads the AI's ratings (see freshness.py).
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
from .cv import tailor
from .profile import Profile, Taxonomy, jd_keywords
from .textutil import contains_term, fold, points

WEIGHTS = {"must_have": 2, "nice_to_have": 1}  # a requirement's weight in the formula
TAILORED = ("percent", "up_to", "tier", "points", "out_of", "requirements")  # kept of a Tailored CV's match
CREDIT = {"met": 1.0, "partly_met": 0.5, "not_met": 0.0, "unknown": 0.0}
LABELS = {"ai": "Estimate (±10)", "rough": "Rough estimate (no AI)"}
NOT_REQUIREMENTS = ("languages", "company_signals")  # taxonomy categories a rough estimate leaves out
NOT_THE_EMPLOYERS = ("An estimate (±10), not the employer's score: each employer sets up its system its own way, "
                     "and many don't score candidates at all.")
NO_REJECTION = ("A low number doesn't mean rejection: recruiters still read applications, and automatic "
                "rejections usually come from knockout questions, not from a match score.")
METHOD_CAVEATS = {
    "ai": "The AI read the posting's requirements and rated each on what your CV shows; only a rating backed by "
          "something your CV holds earns credit, and the AI can still be wrong.",
    "rough": "Rough estimate (no AI): it counts the keyword list's terms in the posting that your CV names; it can't "
             "tell what the employer requires or how well you meet it.",
}


def is_rough(ats: dict) -> bool:
    """Whether an ATS match is the rough estimate (no AI) rather than the AI's estimate."""
    return ats["method"] == "rough"


def real_gaps(ats: dict | None) -> list[dict]:
    """The Must-haves an AI estimate rates not met on the CV that the Fact bank can't prove either: real gaps, not
    something tailoring could surface. A rough estimate's Must-haves are only keywords of the posting's requirements
    section, so it has no real gaps. (A match stored before the Fact bank's proof was recorded has none either, until
    it is worked out again.)"""
    if not ats or is_rough(ats):
        return []
    return [r for r in ats["requirements"] if r["kind"] == "must_have" and r["rating"] == "not_met"
            and "proof" in r and not r["proof"]]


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
    if tax.canonical(skill):
        return tax.canonical(skill)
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
        if not isinstance(item, dict) or str(item.get("kind")) not in WEIGHTS:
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


RATE_SYSTEM = """You rate how well a candidate's CV shows each requirement of a job posting, as an employer's applicant
tracking system reading that CV would.
For each requirement give a rating: "met", "partly_met", "not_met", or "unknown" when the CV neither shows nor rules
it out. In references cite the references (in square brackets before each bullet, certification, education entry and
language) of what in the CV shows it, each exactly as written inside the square brackets, without the square brackets
(c1_r1_b1, language:English). Only credit what the CV shows."""

RATE_USER = """<cv>
{cv}
</cv>

<requirements>
{requirements}
</requirements>

Return JSON: {{"ratings": [{{"skill": str, "rating": "met" | "partly_met" | "not_met" | "unknown",
  "references": [str]}}, ...]}}"""


def rate(llm, requirements: list[dict], cv: dict, profile: Profile) -> list[dict]:
    """Each requirement with the AI's rating of how a CV (the master CV or a Tailored CV, in cv.tailor's shape) shows
    it, and the references it cites; then the Fact bank's proof of it (see `with_proof`)."""
    data = llm.complete_json(RATE_SYSTEM, RATE_USER.format(cv=tailor.reading(cv, profile.years_pm),
                                                           requirements=json.dumps(requirements, ensure_ascii=False)))
    by_skill = {}
    for item in data.get("ratings") or []:
        if isinstance(item, dict):
            by_skill.setdefault(canonical(str(item.get("skill") or "").strip(), profile.tax), item)
    held = tailor.references(cv)
    out = []
    for r in requirements:
        item = by_skill.get(r["skill"], {})
        rating = str(item.get("rating")) if str(item.get("rating")) in CREDIT else "unknown"
        evidence = list(dict.fromkeys(bare_reference(i) for i in item.get("references") or []))  # each once
        # guard: a reference the CV doesn't hold, or credit with no reference, earns nothing
        if any(i not in held for i in evidence) or (CREDIT[rating] and not evidence):
            rating = "unknown"
        out.append({**r, "rating": rating, "evidence": [] if rating == "unknown" else evidence})
    return with_proof(out, cv, profile)


WRAPS = ("[]", '""', "''", "``", "“”", "‘’")  # what the AI may wrap a cited reference in


def bare_reference(cited) -> str:
    """A reference as the AI cited it, without what it may wrap it in: square brackets (the way the CV shows it to the
    AI), quotes, backticks and spaces. The guard then checks it against what the CV holds, as for any reference (#5)."""
    text = str(cited).strip()
    while len(text) >= 2 and text[0] + text[-1] in WRAPS:
        text = text[1:-1].strip()
    return text


def with_proof(requirements: list[dict], cv: dict, profile: Profile) -> list[dict]:
    """Each rated requirement with `proof`, the Fact bank references proving its skill (bullets, languages, education
    entries, certifications), and `surface`: whether a Tailored CV could surface it truthfully, because the Fact bank
    proves what this CV doesn't show (it isn't met here, and the CV doesn't name it)."""
    named = fold(tailor.words(cv))
    out = []
    for r in requirements:
        proof = profile.proof(r["skill"], fields=True)
        shown = r["rating"] == "met" or any(contains_term(named, v) for v in profile.tax.variants(r["skill"]))
        out.append({**r, "proof": proof, "surface": bool(proof) and not shown})
    return out


def _whole(x: float) -> int:
    return math.floor(x + 0.5)


def tier(requirements: list[dict]) -> str:
    """A: every Must-have met and more than half the Nice-to-haves (or every Must-have met when the posting lists no
    Nice-to-haves); B: every Must-have met; C: more than half the Must-haves met; D: otherwise. Only a fully met
    requirement counts as met here."""
    must = [r for r in requirements if r["kind"] == "must_have"]
    nice = [r for r in requirements if r["kind"] == "nice_to_have"]
    must_met = sum(r["rating"] == "met" for r in must)
    nice_met = sum(r["rating"] == "met" for r in nice)
    if must_met == len(must):
        return "A" if not nice or 2 * nice_met > len(nice) else "B"  # with no Nice-to-haves, "most of none" is met
    return "C" if 2 * must_met > len(must) else "D"


def explain(requirements: list[dict], method: str, posting: str, notes: list[str] = ()) -> dict:
    """The ATS match explanation for rated requirements; `notes` say why it fell back to a rough estimate."""
    out_of = sum(WEIGHTS[r["kind"]] for r in requirements)
    points = sum(WEIGHTS[r["kind"]] * CREDIT[r["rating"]] for r in requirements)
    unknown = sum(WEIGHTS[r["kind"]] for r in requirements if r["rating"] == "unknown")
    return {"percent": _whole(100 * points / out_of), "up_to": _whole(100 * (points + unknown) / out_of),
            "points": points, "out_of": out_of, "tier": tier(requirements) if method == "ai" else None,
            "method": method, "label": LABELS[method], "requirements": requirements,
            "caveats": [*notes, METHOD_CAVEATS[method], NOT_THE_EMPLOYERS, NO_REJECTION],
            "posting_hash": posting_hash(posting)}


def rough(posting: str, profile: Profile, tax: Taxonomy, cv: dict, notes: list[str] = ()) -> dict | None:
    """The rough estimate (no AI) of a CV (the master CV or a Tailored CV, in cv.tailor's shape): the posting's
    taxonomy terms, each once, met when the CV names it, with the Fact bank's proof the CV holds as its evidence. None
    when the posting holds no term at all."""
    terms = {k: v for k, v in jd_keywords(tax, posting).items() if v["category"] not in NOT_REQUIREMENTS}
    named, held = fold(tailor.words(cv)), tailor.references(cv)
    requirements = []
    for skill, v in sorted(terms.items(), key=lambda kv: not kv[1]["required"]):
        met = any(contains_term(named, x) for x in tax.variants(skill))
        requirements.append({"kind": "must_have" if v["required"] else "nice_to_have", "skill": skill, "quote": "",
                             "rating": "met" if met else "not_met",
                             "evidence": profile.proof(skill, held=held, fields=True) if met else []})
    return explain(with_proof(requirements, cv, profile), "rough", posting, notes) if requirements else None


def ats_of(row) -> dict | None:
    """The ATS match stored with a tracker row, or None when the Job has none."""
    return json.loads(row["ats_explanation"]) if row["ats_explanation"] else None


RATING_WORDS = {"met": "met", "partly_met": "partly met", "not_met": "not met", "unknown": "unknown"}
MARKS = {"met": "+", "partly_met": "~", "not_met": "-", "unknown": "?"}
KIND_WORDS = {"must_have": "Must-haves", "nice_to_have": "Nice-to-haves"}
ROUGH_WORDS = {"must_have": "From the posting's requirements", "nice_to_have": "Elsewhere in the posting"}
SURFACE_WORDS = "could be surfaced by tailoring (your Fact bank proves it, your CV doesn't name it)"
ROUGH_SORTS = [("in your CV", lambda r: r["rating"] == "met"), (SURFACE_WORDS, lambda r: r.get("surface")),
               ("not in your CV or your Fact bank", lambda r: r["rating"] != "met" and not r.get("surface"))]
HOW = {
    "ai": "each Must-have counts 2 points and each Nice-to-have 1; partly met earns half, and an unknown earns "
          "nothing until your CV shows it",
    "rough": "a keyword from the posting's requirements counts 2 points and any other keyword 1, each once, "
             "earned when your CV names it",
}


def headline(ats: dict) -> str:
    """The number as the Candidate reads it everywhere: percent, the "up to" value, the tier, and the label."""
    up_to = f", up to {ats['up_to']}% if the unknowns are met" if ats["up_to"] != ats["percent"] else ""
    tier_part = f" · Tier {ats['tier']}" if ats["tier"] else ""
    return f"{ats['percent']}%{up_to}{tier_part} · {ats['label']}"


CITED_FIELDS = {"language": "Language", "education": "Education", "certification": "Certification"}


def evidence(where: str, refs: list[str], references: dict[str, str]) -> list[dict]:
    """What backs a rating, as the Candidate reads it (on the board and in `gmj show`): the text of each Fact bank
    bullet or entry it cites, a language, education entry or certification named as such, and never a reference's
    id. A reference no longer in the Fact bank isn't shown."""
    out = []
    for ref in refs:
        if ref not in references:
            continue
        kind = ref.split(":", 1)[0] if ":" in ref else None
        text = f"{CITED_FIELDS[kind]}: {references[ref]}" if kind in CITED_FIELDS else references[ref]
        out.append({"from": where, "text": text})
    return out


def _cited(where: str, refs: list[str], references: dict[str, str] | None) -> list[str]:
    """Each reference under a requirement, with its text (`references`: reference -> text, the Fact bank's now)."""
    return [f'        {e["from"]}: "{e["text"]}"' for e in evidence(where, refs, references or {})]


def _requirement(r: dict, references: dict[str, str] | None) -> list[str]:
    quote = f' — "{r["quote"]}"' if r["quote"] else ""
    words = RATING_WORDS[r["rating"]]
    if r.get("surface"):
        words += ", could be surfaced by tailoring"
    elif r["kind"] == "must_have" and r["rating"] == "not_met" and "proof" in r and not r["proof"]:
        words += ", and your Fact bank doesn't prove it"
    return [f"    {MARKS[r['rating']]} {r['skill']}: {words}{quote}", *_cited("Your CV", r["evidence"], references),
            *(_cited("Your Fact bank", r["proof"], references) if r.get("surface") else [])]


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


def render_ats(ats: dict, references: dict[str, str] | None = None) -> list[str]:
    """The ATS match as plain-word lines, for `gmj show`; `references` (reference -> text, see
    `Profile.references`) shows the words of each bullet or Fact bank entry a rating cites."""
    lines = [f"ATS match: {headline(ats)}", *tailoring_lines(ats)]
    for kind in WEIGHTS:
        group = [r for r in ats["requirements"] if r["kind"] == kind]
        if not group:
            continue
        if is_rough(ats):
            sorts = {words: [r["skill"] for r in group if which(r)] for words, which in ROUGH_SORTS}
            lines += [f"  {ROUGH_WORDS[kind]}, {words}: {', '.join(skills)}" for words, skills in sorts.items() if skills]
            continue
        met = sum(r["rating"] == "met" for r in group)
        lines += [f"  {KIND_WORDS[kind]} ({met} of {len(group)} met):",
                  *(line for r in group for line in _requirement(r, references))]
    lines += [f"  How it's calculated: {HOW[ats['method']]}; {points(ats['points'])} of {ats['out_of']} points.",
              *render_system(ats.get("system"), is_rough(ats)),
              "  Keep in mind:", *(f"    · {c}" for c in ats["caveats"]), *render_checks(ats.get("checks"))]
    return [line for line in lines if line is not None]
