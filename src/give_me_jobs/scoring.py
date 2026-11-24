"""Job Fit Score (0-100) with the project's weights. Heuristic always runs; the LLM rubric refines it when available."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .evidence import PAIRS, gaps, term_pairs, verbatim
from .filters.role import title_seniority
from .profile import Profile, Taxonomy, jd_keywords, required_years
from .textutil import fold

WEIGHTS = {
    "pm_responsibilities": 25,
    "experience_seniority": 20,
    "technical_domain": 20,
    "ai_data_software": 15,
    "company_strategy": 10,
    "language_collaboration": 10,
}
LABELS = {
    "pm_responsibilities": "Product Management responsibilities and ownership",
    "experience_seniority": "Experience and seniority alignment",
    "technical_domain": "Technical and domain alignment",
    "ai_data_software": "AI, data, and software product relevance",
    "company_strategy": "Company, product, and strategic alignment",
    "language_collaboration": "Language and collaboration requirements",
}
SENIORITY_FIT = {"senior": 1.0, "lead": 0.9, "mid": 0.9, "staff": 0.65, "associate": 0.6, "head": 0.4}
PREFERRED_SIGNALS = {"Fintech", "B2B", "SaaS", "AI-native", "Startup", "Remote-first", "Payments", "Capital Markets",
                     "Financial Infrastructure", "Platform", "APIs", "0-to-1"}


@dataclass
class Fit:
    total: int
    parts: dict[str, float]
    reasons: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    method: str = "heuristic"
    unmet_mandatory: list[str] = field(default_factory=list)
    cover_letter_recommended: bool = False
    eligibility_quote: str = ""
    eligibility_verdict: str = ""
    found: dict[str, list[str]] = field(default_factory=dict)    # per component: what earned points, plain words
    lacking: dict[str, list[str]] = field(default_factory=dict)  # per component: what cost points, plain words
    evidence: dict[str, list[dict]] = field(default_factory=dict)  # per component: {quote, bullet_id} pairs
    gaps: list[dict] = field(default_factory=list)  # {term, kind}: what the posting asks that no bullet proves


def _sentence(note: str) -> str:
    return note[:1].upper() + note[1:]


def heuristic(title: str, jd: str, role_tier: str, profile: Profile, tax: Taxonomy) -> Fit:
    kw = jd_keywords(tax, jd)
    f = fold(jd)
    gaps_found = gaps(jd, profile, tax)
    parts, reasons, risks = {}, [], []
    found: dict[str, list[str]] = {}
    lacking: dict[str, list[str]] = {}

    def plus(component: str, note: str) -> None:
        found.setdefault(component, []).append(note)
        reasons.append(_sentence(note))

    def minus(component: str, note: str) -> None:
        lacking.setdefault(component, []).append(note)
        risks.append(_sentence(note))

    pm_terms = [k for k, v in kw.items() if v["category"] == "pm"]
    ratio = min(1.0, len(pm_terms) / 7)
    mult = 1.0 if role_tier == "primary" else 0.85
    parts["pm_responsibilities"] = 25 * (0.25 + 0.75 * ratio) * mult
    if ratio >= 0.7:
        plus("pm_responsibilities", f"the posting describes real product ownership ({', '.join(pm_terms[:5])})")
    elif ratio < 0.4:
        minus("pm_responsibilities", "the posting describes few product-ownership responsibilities")

    req = required_years(jd)
    cand = profile.years_pm
    if req is None:
        yrs = 0.8
    else:
        diff = req - cand
        yrs = 1.0 if diff <= 0 else 0.8 if diff == 1 else 0.6 if diff == 2 else 0.3
        if diff > 0:
            minus("experience_seniority", f"asks for {req}+ years; you have {cand} in product")
    sen = title_seniority(title)
    parts["experience_seniority"] = 20 * (0.5 * yrs + 0.5 * SENIORITY_FIT.get(sen, 0.8))
    if sen in ("staff", "head"):
        minus("experience_seniority", f"a {sen}-level title is a stretch")
    elif sen == "associate":
        minus("experience_seniority", "the role is below your seniority")

    td = [k for k, v in kw.items() if v["category"] in ("technical", "domain")]
    td_have = [k for k in td if profile.has(k)]
    td_ratio = len(td_have) / len(td) if td else 0.6
    parts["technical_domain"] = 20 * (0.2 + 0.8 * td_ratio)
    if td_have:
        plus("technical_domain", f"in both the posting and your CV: {', '.join(td_have[:6])}")
    missing_td = [k for k in td if k not in td_have and kw[k].get("required")]
    unproven = {g["term"] for g in gaps_found if g["kind"] == "unproven"}
    for words, terms in (("not in your CV", [k for k in missing_td if k not in unproven]),
                         ("not proven by your Fact bank", [k for k in missing_td if k in unproven])):
        if terms:
            minus("technical_domain", f"required by the posting, {words}: {', '.join(terms[:5])}")

    ai = [k for k, v in kw.items() if v["category"] == "ai"]
    ai_have = [k for k in ai if profile.has(k)]
    intensity = min(1.0, len(ai) / 4)
    match = (len(ai_have) / len(ai)) if ai else 1.0
    software = 0.35 if re.search(r"\b(software|saas|platform|app|api|digital product)\b", f) else 0.2
    parts["ai_data_software"] = 15 * min(1.0, software + 0.65 * intensity * (0.6 + 0.4 * match))
    if len(ai) >= 2:
        plus("ai_data_software", f"the posting's AI focus matches your CV ({', '.join(ai[:4])})")

    signals = [k for k in kw if k in PREFERRED_SIGNALS]
    parts["company_strategy"] = 10 * (0.4 + 0.6 * min(1.0, len(signals) / 3))

    lang = 8.0
    other = re.search(r"\b(german|french|japanese|mandarin|chinese|korean|italian|dutch|hebrew|arabic|russian|polish|turkish|hindi)\b[^.\n]{0,40}\b(fluen|native|proficien|required|business level)", f) \
        or re.search(r"\b(fluen\w*|native|proficien\w*)\b[^.\n]{0,25}\b(german|french|japanese|mandarin|chinese|korean|italian|dutch|hebrew|arabic|russian|polish|turkish|hindi)\b", f)
    if other:
        lang = 2.0
        minus("language_collaboration", f"requires a language you don't list ({other.group(0)[:40]})")
    if re.search(r"\b(portuguese|portugues|spanish|espanol)\b", f):
        lang += 1.5
        plus("language_collaboration", "the posting values Portuguese or Spanish")
    if re.search(r"\b(async|asynchronous|distributed team|remote-first|cross-functional)\b", f):
        lang += 1
    parts["language_collaboration"] = min(10.0, lang)

    total = round(sum(parts.values()))
    return Fit(total=total, parts={k: round(v, 1) for k, v in parts.items()}, reasons=reasons[:4], risks=risks[:5],
               found=found, lacking=lacking, evidence=term_pairs(jd, profile, tax), gaps=gaps_found)


LLM_SYSTEM = """You are a rigorous, honest career analyst scoring how well a candidate fits a job.
Score each criterion with its maximum: pm_responsibilities 25, experience_seniority 20, technical_domain 20,
ai_data_software 15, company_strategy 10, language_collaboration 10.
Be conservative: do not inflate scores. Only credit experience that appears in the candidate profile.
Also judge whether a person living in Brazil can be hired. For remote_eligibility give "yes" only if the posting
explicitly allows Brazil, LATAM, South America, the Americas, or worldwide without excluding Brazil; quote the exact
sentence from the posting in eligibility_quote (copy it verbatim; empty string if none)."""

LLM_USER = """<candidate_profile>
{profile}
</candidate_profile>

<job_posting>
Company: {company}
Title: {title}
Location field: {location}
{jd}
</job_posting>

Return JSON:
{{"scores": {{"pm_responsibilities": int, "experience_seniority": int, "technical_domain": int,
  "ai_data_software": int, "company_strategy": int, "language_collaboration": int}},
 "top_reasons": [{{"component": one of the score keys above, "text": str,
                  "evidence": [{{"quote": words copied exactly from the job posting,
                                "bullet_id": the [id] of the profile bullet that proves it}}, ...up to 3]}}, ...up to 4],
 "risks": [{{"component": one of the score keys above, "text": str}}, ...up to 4],
 "unmet_mandatory": [str],          // hard requirements the candidate clearly does not meet (empty if none)
 "remote_eligibility": "yes" | "no" | "unclear",
 "eligibility_quote": str,
 "relocation_or_office_required": bool,
 "cover_letter_recommended": bool}}"""


def llm_score(llm, profile: Profile, company: str, title: str, location: str, jd: str) -> Fit:
    data = llm.complete_json(LLM_SYSTEM, LLM_USER.format(profile=profile.condensed(), company=company, title=title,
                                                          location=location, jd=jd[:14000]))
    parts = {}
    for k, w in WEIGHTS.items():
        try:
            parts[k] = float(max(0, min(w, float(data.get("scores", {}).get(k, 0)))))
        except (TypeError, ValueError):
            parts[k] = 0.0
    quote = (data.get("eligibility_quote") or "").strip()
    verdict = data.get("remote_eligibility", "unclear")
    # anti-hallucination: an eligibility quote only counts if it really appears in the posting
    if quote and fold(quote)[:80] not in fold(f"{location}\n{jd}"):
        quote, verdict = "", "unclear"
    if data.get("relocation_or_office_required"):
        verdict = "no"
    reasons, found = _notes(data.get("top_reasons"))
    risks, lacking = _notes(data.get("risks"))
    # the AI's own evidence where it cited a real pair, the posting's terms proven by a bullet elsewhere
    evidence = {**term_pairs(jd, profile, profile.tax), **_cited(data.get("top_reasons"), jd, profile)}
    return Fit(total=round(sum(parts.values())), parts=parts, reasons=reasons, risks=risks, method="llm",
               unmet_mandatory=list(data.get("unmet_mandatory") or []),
               cover_letter_recommended=bool(data.get("cover_letter_recommended")),
               eligibility_quote=quote, eligibility_verdict=verdict, found=found, lacking=lacking,
               evidence=evidence, gaps=gaps(jd, profile, profile.tax))


def _cited(items, jd: str, profile: Profile) -> dict[str, list[dict]]:
    """The evidence pairs the AI cited, per component, keeping only quotes found in the posting (in its own words)
    and bullet ids the Fact bank has."""
    ids, by_component = {b.id for b in profile.bullets}, {}
    for item in list(items or [])[:4]:
        if not isinstance(item, dict) or not isinstance(item.get("component"), str) or item["component"] not in WEIGHTS:
            continue
        pairs = by_component.setdefault(item["component"], [])
        for cited in item.get("evidence") or []:
            if not isinstance(cited, dict) or not all(isinstance(cited.get(k), str) for k in ("quote", "bullet_id")):
                continue
            pair = {"quote": verbatim(cited["quote"], jd), "bullet_id": cited.get("bullet_id")}
            if pair["quote"] and pair["bullet_id"] in ids and pair not in pairs and len(pairs) < PAIRS:
                pairs.append(pair)
    return {k: v for k, v in by_component.items() if v}


def _notes(items) -> tuple[list[str], dict[str, list[str]]]:
    """The AI's reasons (or risks) as plain texts, and those it tagged with a known component, per component."""
    texts, by_component = [], {}
    for item in list(items or [])[:4]:
        text, component = (item.get("text"), item.get("component")) if isinstance(item, dict) else (item, None)
        if not isinstance(text, str) or not text.strip():
            continue
        texts.append(text.strip())
        if component in WEIGHTS:
            by_component.setdefault(component, []).append(text.strip())
    return texts, by_component
