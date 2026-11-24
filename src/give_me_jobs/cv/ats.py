"""CV assessment in three separate dimensions (there is no universal 'ATS score'):
  1. document parsing compatibility   2. job-description alignment   3. candidate qualification alignment
and the tailoring decision: use the CV as it is, light optimisation, custom CV, or the Candidate's review.

The decision follows the Job's ATS match, the number the Candidate sees: its percent, the Must-haves the Fact bank
proves but the CV doesn't name (a Tailored CV can surface them truthfully), and readability failures. The codes are
stored values; the Candidate always reads the decision in plain words (`decision_words`)."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .. import ats_match, checks as readability
from ..profile import Profile, Taxonomy, jd_keywords, required_years
from ..textutil import contains_term, fold
from .parse import ParsedDoc, parse

READY, LIGHT, CUSTOM, MANUAL = "READY", "LIGHT_OPTIMIZATION", "CUSTOM_CV", "MANUAL_REVIEW"
DECISION_WORDS = {READY: "Use your CV as it is", LIGHT: "Light optimisation", CUSTOM: "Custom CV",
                  MANUAL: "Needs your review"}
AS_IS_AT_LEAST = 80  # an ATS match this high, with nothing to surface and a clean read: the CV is used as it is
LIGHT_AT_LEAST = 60  # from here up a light optimisation (reorder, surface proven terms); under it a custom CV


def decision_words(code: str | None) -> str:
    """A tailoring decision as the Candidate reads it."""
    return DECISION_WORDS.get(code or "", "Not decided yet")

HEADINGS = {
    "summary": ["profile", "summary", "professional summary", "about", "about me", "resumo", "perfil"],
    "experience": ["experience", "work experience", "professional experience", "employment", "experiencia", "experiencia profissional"],
    "education": ["education", "formacao", "educacao", "academic background"],
    "skills": ["skills", "core skills", "competencies", "habilidades", "competencias"],
}
ATS_NOTES = {
    "greenhouse": "PDF/DOCX accepted; resume text is parsed into the candidate profile, keep standard headings.",
    "lever": "PDF/DOCX accepted; Lever parses contact + experience; links in the form beat links in the PDF.",
    "ashby": "PDF/DOCX accepted; AI-assisted parsing, single column recommended.",
    "workday": "PDF/DOCX accepted; parser auto-fills experience — review every parsed field; avoid headers/footers.",
    "smartrecruiters": "PDF/DOCX accepted; parsed into profile fields.",
    "icims": "DOCX parses most reliably; PDF accepted.",
    "gupy": "PDF accepted; Brazilian roles often expect a Portuguese CV.",
}
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)[a-z]*\.?"


@dataclass
class Check:
    name: str
    status: str  # pass | warn | fail
    detail: str


@dataclass
class CVAssessment:
    decision: str
    reasons: list[str]
    parsing: list[Check]
    coverage: float
    covered: list[str]
    addable: list[str]           # truthful (in fact bank) but missing from this CV -> safe to add
    gaps: list[str]              # not in fact bank -> must NOT be added; flag honestly
    summary_alignment: float
    qualification: list[Check]
    ats: str
    ats_note: str
    jd_language: str
    keyword_weights: dict = field(default_factory=dict)
    ats_match: int | None = None  # the ATS match percent the decision followed (None: no requirement to match)
    surface: list[str] = field(default_factory=list)  # Must-haves the Fact bank proves but this CV doesn't name

    def to_dict(self) -> dict:
        return asdict(self)


def parsing_checks(doc: ParsedDoc, profile: Profile | None = None) -> list[Check]:
    t = fold(doc.text)
    out: list[Check] = []
    if doc.errors:
        out.append(Check("readable", "fail", "; ".join(doc.errors)))
        return out
    out.append(Check("text_extractable", "pass" if len(doc.text) > 800 else "fail",
                     f"{len(doc.text)} characters of selectable text"))
    found = [k for k, alts in HEADINGS.items() if any(re.search(rf"^\s*{re.escape(a)}\s*$", t, re.M) for a in alts)]
    missing = [k for k in HEADINGS if k not in found]
    out.append(Check("standard_headings", "pass" if not missing else "warn",
                     "found: " + ", ".join(found) + (f"; missing: {', '.join(missing)}" if missing else "")))
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", doc.text)
    phone = re.search(r"\+?\d[\d\s().-]{8,}\d", doc.text)
    linkedin = "linkedin.com" in t
    in_hf = any("@" in h or "linkedin" in h.lower() for h in doc.header_footer_text)
    out.append(Check("contact_details", "pass" if email and phone and linkedin and not in_hf else "warn",
                     f"email={'yes' if email else 'no'}, phone={'yes' if phone else 'no'}, linkedin={'yes' if linkedin else 'no'}"
                     + ("; contact sits in header/footer (some parsers skip it)" if in_hf else "")))
    dates = re.findall(rf"\b{MONTH}\s+\d{{4}}\b|\b\d{{1,2}}/\d{{4}}\b", t)
    n_roles = sum(len(e.get("roles", [])) for e in profile.data.get("experience", [])) if profile else 3
    out.append(Check("dates_parseable", "pass" if len(dates) >= n_roles else "warn",
                     f"{len(dates)} 'Month YYYY' dates found (expected ≥ {n_roles})"))
    if profile:
        missing_bits = []
        for exp in profile.data.get("experience", []):
            if not contains_term(t, exp["company"]):
                missing_bits.append(exp["company"])
            missing_bits += [r["title"] for r in exp.get("roles", []) if not contains_term(t, r["title"])]
        out.append(Check("titles_and_companies", "pass" if not missing_bits else "warn",
                         "all job titles and companies extractable" if not missing_bits else f"not found as text: {missing_bits}"))
    out.append(Check("no_images", "pass" if doc.images == 0 else "warn", f"{doc.images} image(s)"))
    out.append(Check("no_tables_or_text_boxes", "pass" if doc.tables == 0 and doc.text_boxes == 0 else "warn",
                     f"{doc.tables} table(s), {doc.text_boxes} text box(es)"))
    out.append(Check("single_column", "pass" if not doc.multi_column_pages else "warn",
                     "single-column reading order" if not doc.multi_column_pages else f"multi-column layout suspected on page(s) {doc.multi_column_pages}"))
    out.append(Check("headers_footers", "pass" if not doc.header_footer_text else "warn",
                     "no running header/footer text" if not doc.header_footer_text else f"header/footer text: {doc.header_footer_text[:2]}"))
    out.append(Check("plain_glyphs", "pass" if doc.private_use_chars == 0 else "warn",
                     f"{doc.private_use_chars} icon/private-use glyph(s) (may parse as garbage)"))
    out.append(Check("length", "pass" if doc.pages <= 2 else "warn", f"{doc.pages} page(s)"))
    out.append(Check("file_format", "pass" if doc.fmt in ("pdf", "docx") else "fail", doc.fmt.upper()))
    return out


def detect_language(text: str) -> str:
    f = fold(text)
    pt = len(re.findall(r"\b(voce|para|com|experiencia|produto|nao|sao|uma|vaga|requisitos|trabalho)\b", f))
    es = len(re.findall(r"\b(usted|experiencia|producto|trabajo|requisitos|empresa|nosotros|equipo)\b", f))
    en = len(re.findall(r"\b(you|the|and|with|experience|product|we|our|team)\b", f))
    return "pt" if pt > en * 0.6 and pt > es else "es" if es > en * 0.6 else "en"


def assess(cv_path: Path, jd: str, title: str, ats: str, profile: Profile, tax: Taxonomy,
           unmet_mandatory: list[str] | None = None, cv_language: str = "en",
           match: dict | None = None,
           limits: readability.FileLimits = readability.GENERAL_LIMITS) -> CVAssessment:
    """`match`: the Job's ATS match explanation; without one, the rough estimate (no AI) stands in. `limits`: the
    employer system's CV file limits, for the readability check."""
    doc = parse(cv_path)
    checks = parsing_checks(doc, profile)
    cv_f = fold(doc.text)

    kw = jd_keywords(tax, jd)
    kw = {k: v for k, v in kw.items() if v["category"] not in ("languages", "company_signals")}
    covered, addable, gaps = [], [], []
    tot = cov = 0.0
    for k, v in sorted(kw.items(), key=lambda kv: -kv[1]["weight"]):
        variants = next((vs for _, c, vs in tax.terms if c == k), [k])
        w = v["weight"]
        tot += w
        if any(contains_term(cv_f, x) for x in variants):
            covered.append(k)
            cov += w
        elif profile.has(k):
            addable.append(k)
        else:
            gaps.append(k)
    coverage = round(cov / tot, 2) if tot else 1.0

    summary = fold((profile.data.get("summaries") or {}).get("default", ""))
    top = list(kw)[:6]
    s_hits = sum(1 for k in top if any(contains_term(summary, x) for x in next((vs for _, c, vs in tax.terms if c == k), [k])))
    summary_alignment = round(s_hits / len(top), 2) if top else 1.0

    qual: list[Check] = []
    req = required_years(jd)
    if req is not None:
        qual.append(Check("years_experience", "pass" if req <= profile.years_pm else "warn",
                          f"JD asks {req}+ years; CV shows {profile.years_pm} in product (since {profile.data.get('pm_start')})"))
    jl = fold(jd)
    if re.search(r"\b(mba|master'?s degree|phd)\b[^.\n]{0,30}\b(required|must)\b", jl):
        qual.append(Check("degree", "warn", "JD requires a graduate degree not in your CV"))
    if re.search(r"\b(computer science|cs degree)\b", jl):
        degrees = [e["degree"] for e in profile.data.get("education", []) if e.get("degree")]
        held = "; ".join(degrees) or "no degree"
        if any(re.search(r"\b(computer science|computing|software engineering)\b", fold(d)) for d in degrees):
            qual.append(Check("degree_field", "pass", f"JD mentions a CS degree; your Fact bank lists {held}"))
        else:
            qual.append(Check("degree_field", "warn", f"JD mentions a CS degree; your Fact bank lists {held} "
                                                      "(address via technical experience)"))
    lang = re.search(r"\b(german|french|japanese|mandarin|korean|italian|dutch|hebrew)\b[^.\n]{0,40}\b(fluen|native|required)", jl)
    if lang:
        qual.append(Check("language", "fail", f"requires {lang.group(1)}"))
    req_gaps = [g for g in gaps if kw[g].get("required") and kw[g]["weight"] >= 2.0]
    if req_gaps:
        qual.append(Check("required_skills", "warn", f"required in JD but not in your fact bank: {', '.join(req_gaps)}"))
    for u in unmet_mandatory or []:
        qual.append(Check("unmet_mandatory", "fail", u))

    match = match if match is not None else ats_match.rough(jd, profile, tax)
    percent = match["percent"] if match else None
    surface = [r["skill"] for r in (match or {}).get("requirements", [])
               if r["kind"] == "must_have" and profile.has(r["skill"])
               and not any(contains_term(cv_f, v) for v in tax.variants(r["skill"]))]
    addable = list(dict.fromkeys(surface + addable))  # the Tailored CV names the Must-haves first
    jd_lang = detect_language(jd)
    decision, reasons = _decide(percent, surface, readability_failures(cv_path, checks, limits),
                                [c for c in qual if c.status == "fail"], jd_lang, cv_language)
    if gaps:
        reasons.append(f"Not in your Fact bank, so never added: {', '.join(gaps[:8])}.")
    return CVAssessment(decision=decision, reasons=reasons, parsing=checks, coverage=coverage, covered=covered,
                        addable=addable, gaps=gaps, summary_alignment=summary_alignment, qualification=qual,
                        ats=ats or "unknown", ats_note=ATS_NOTES.get(ats, "PDF and DOCX are the safest formats."),
                        jd_language=jd_lang, keyword_weights={k: v["weight"] for k, v in kw.items()},
                        ats_match=percent, surface=surface)


def readability_failures(cv_path: Path, checks: list[Check],
                         limits: readability.FileLimits = readability.GENERAL_LIMITS) -> list[Check]:
    """What the CV readability check (checks.py: the parsing checks plus the system's file format and size limits)
    finds this CV failing: each one a risk of the employer's system not scoring it at all."""
    return [Check(i["name"], i["status"], i["detail"])
            for i in readability.readability(cv_path, checks, limits)["items"] if i["status"] == "fail"]


def _decide(percent: int | None, surface: list[str], unreadable: list[Check], qual_fail: list[Check],
            jd_lang: str, cv_lang: str) -> tuple[str, list[str]]:
    """The tailoring decision and its reasons, in plain words."""
    if qual_fail:
        return MANUAL, ["A mandatory requirement is not met or can't be verified: "
                        + "; ".join(c.detail for c in qual_fail) + "."]
    if unreadable:
        return CUSTOM, ["Your CV risks not being read by the employer's system ("
                        + "; ".join(c.detail for c in unreadable)
                        + "), so a clean single-column DOCX will be made."]
    if jd_lang != cv_lang:
        return CUSTOM, [f"The posting is in '{jd_lang}' and your CV in '{cv_lang}'."]
    if percent is None:
        return READY, ["The posting states no requirement to match your CV against, so it is used as it is."]
    named = (f"{len(surface)} Must-have{'s' if len(surface) > 1 else ''} your Fact bank proves but your CV doesn't "
             f"name: {', '.join(surface)}; the Tailored CV names {'them' if len(surface) > 1 else 'it'}.") \
        if surface else ""
    if percent >= AS_IS_AT_LEAST and not surface:
        return READY, [f"ATS match {percent}% and your CV reads cleanly, so it is used as it is."]
    if percent >= LIGHT_AT_LEAST:
        return LIGHT, [f"ATS match {percent}%" + (f": {named}" if named else
                       f" is under {AS_IS_AT_LEAST}%: your most relevant bullets and skills go first.")]
    return CUSTOM, [f"ATS match {percent}% is under {LIGHT_AT_LEAST}%: a custom version puts your most relevant "
                    "facts in the posting's terms." + (f" {named}" if named else "")]


def baseline_report(cv_path: Path, profile: Profile) -> str:
    doc = parse(cv_path)
    lines = [f"# Baseline ATS parsing check — {cv_path.name}", "",
             "Parsing compatibility only (job-description alignment is assessed per job).", ""]
    for c in parsing_checks(doc, profile):
        icon = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}[c.status]
        lines.append(f"- **{icon}** `{c.name}` — {c.detail}")
    return "\n".join(lines)
