"""Job Fit Score (0-100) with the project's weights. Heuristic always runs; the LLM rubric refines it when available."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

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

    def band(self, apply_t: int = 75, review_t: int = 65) -> str:
        if self.total >= 85:
            return "excellent"
        if self.total >= apply_t:
            return "strong"
        if self.total >= review_t:
            return "potential"
        return "low"


def heuristic(title: str, jd: str, role_tier: str, profile: Profile, tax: Taxonomy) -> Fit:
    kw = jd_keywords(tax, jd)
    f = fold(jd)
    parts, reasons, risks = {}, [], []

    pm_terms = [k for k, v in kw.items() if v["category"] == "pm"]
    ratio = min(1.0, len(pm_terms) / 7)
    mult = 1.0 if role_tier == "primary" else 0.85
    parts["pm_responsibilities"] = 25 * (0.25 + 0.75 * ratio) * mult
    if ratio >= 0.7:
        reasons.append(f"Real PM ownership in the JD ({', '.join(pm_terms[:5])})")
    elif ratio < 0.4:
        risks.append("Few product-ownership responsibilities described")

    req = required_years(jd)
    cand = profile.years_pm
    if req is None:
        yrs = 0.8
    else:
        diff = req - cand
        yrs = 1.0 if diff <= 0 else 0.8 if diff == 1 else 0.6 if diff == 2 else 0.3
        if diff > 0:
            risks.append(f"Asks for {req}+ years; you have {cand} in product")
    sen = title_seniority(title)
    parts["experience_seniority"] = 20 * (0.5 * yrs + 0.5 * SENIORITY_FIT.get(sen, 0.8))
    if sen in ("staff", "head"):
        risks.append(f"Title seniority '{sen}' is a stretch")
    elif sen == "associate":
        risks.append("Role is below your seniority")

    td = [k for k, v in kw.items() if v["category"] in ("technical", "domain")]
    td_have = [k for k in td if profile.has(k)]
    td_ratio = len(td_have) / len(td) if td else 0.6
    parts["technical_domain"] = 20 * (0.2 + 0.8 * td_ratio)
    if td_have:
        reasons.append(f"Domain/technical overlap: {', '.join(td_have[:6])}")
    missing_td = [k for k in td if k not in td_have and kw[k].get("required")]
    if missing_td:
        risks.append(f"Required areas not in your CV: {', '.join(missing_td[:5])}")

    ai = [k for k, v in kw.items() if v["category"] == "ai"]
    ai_have = [k for k in ai if profile.has(k)]
    intensity = min(1.0, len(ai) / 4)
    match = (len(ai_have) / len(ai)) if ai else 1.0
    software = 0.35 if re.search(r"\b(software|saas|platform|app|api|digital product)\b", f) else 0.2
    parts["ai_data_software"] = 15 * min(1.0, software + 0.65 * intensity * (0.6 + 0.4 * match))
    if len(ai) >= 2:
        reasons.append(f"AI focus matches your agent work ({', '.join(ai[:4])})")

    signals = [k for k in kw if k in PREFERRED_SIGNALS]
    parts["company_strategy"] = 10 * (0.4 + 0.6 * min(1.0, len(signals) / 3))

    lang = 8.0
    other = re.search(r"\b(german|french|japanese|mandarin|chinese|korean|italian|dutch|hebrew|arabic|russian|polish|turkish|hindi)\b[^.\n]{0,40}\b(fluen|native|proficien|required|business level)", f) \
        or re.search(r"\b(fluen\w*|native|proficien\w*)\b[^.\n]{0,25}\b(german|french|japanese|mandarin|chinese|korean|italian|dutch|hebrew|arabic|russian|polish|turkish|hindi)\b", f)
    if other:
        lang = 2.0
        risks.append(f"Requires a language you don't list ({other.group(0)[:40]})")
    if re.search(r"\b(portuguese|portugues|spanish|espanol)\b", f):
        lang += 1.5
        reasons.append("Values Portuguese/Spanish")
    if re.search(r"\b(async|asynchronous|distributed team|remote-first|cross-functional)\b", f):
        lang += 1
    parts["language_collaboration"] = min(10.0, lang)

    total = round(sum(parts.values()))
    return Fit(total=total, parts={k: round(v, 1) for k, v in parts.items()}, reasons=reasons[:4], risks=risks[:5])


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
 "top_reasons": [str, ...up to 4],
 "risks": [str, ...up to 4],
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
    return Fit(total=round(sum(parts.values())), parts=parts, reasons=list(data.get("top_reasons") or [])[:4],
               risks=list(data.get("risks") or [])[:4], method="llm",
               unmet_mandatory=list(data.get("unmet_mandatory") or []),
               cover_letter_recommended=bool(data.get("cover_letter_recommended")),
               eligibility_quote=quote, eligibility_verdict=verdict)
