"""CV assessment in three separate dimensions (there is no universal 'ATS score'):
  1. document parsing compatibility   2. job-description alignment   3. candidate qualification alignment
and the tailoring decision: use the CV as it is, light optimisation, custom CV, or the Candidate's review.

The decision follows only the Job's ATS match of the master CV, the number the Candidate sees, and its separate
checks: a Must-have the Fact bank can't prove (a real gap) or a failed knockout needs the Candidate's review; a CV the
employer's system may not read, or in another language than the posting, gets a custom CV; otherwise the percent and
the Must-haves the Fact bank proves but the CV doesn't name (a Tailored CV can surface them truthfully) decide. The
codes are stored values; the Candidate always reads the decision in plain words (`decision_words`)."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .. import ats_match, checks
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
    covered: list[str]
    addable: list[str]           # truthful (in fact bank) but missing from this CV -> safe to add
    gaps: list[str]              # not in fact bank -> must NOT be added; flag honestly
    qualification: list[Check]
    ats: str
    file_limits: str             # the CV file limits it was read against: the employer system's, or general rules
    jd_language: str
    ats_match: int | None = None  # the ATS match percent the decision followed (None: no requirement to match)
    surface: list[str] = field(default_factory=list)  # Must-haves the Fact bank proves but this CV doesn't name

    @property
    def as_is(self) -> bool:
        return self.decision == READY

    @property
    def custom(self) -> bool:
        return self.decision == CUSTOM

    @property
    def needs_review(self) -> bool:
        return self.decision == MANUAL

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


QUALIFICATION_LABELS = {"years_experience": "Years of experience", "degree": "Graduate degree",
                        "degree_field": "Degree field", "required_skills": "Required skills"}


def _qualifications(jd: str, profile: Profile, gaps: list[str], kw: dict) -> list[Check]:
    """What the posting asks of the Candidate's record, against the Fact bank, shown with the decision (it doesn't
    make it: the ATS match and its checks do)."""
    qual: list[Check] = []
    req, years = required_years(jd), profile.years_in_product
    if req is not None:
        qual.append(Check("years_experience", "pass" if years is not None and req <= years else "warn",
                          f"The posting asks for {req}+ years; your CV shows {years} in product" if years is not None
                          else f"The posting asks for {req}+ years; your Fact bank has no start date for your "
                               "product experience"))
    jl = fold(jd)
    if re.search(r"\b(mba|master'?s degree|phd)\b[^.\n]{0,30}\b(required|must)\b", jl):
        qual.append(Check("degree", "warn", "The posting requires a graduate degree not in your CV"))
    if re.search(r"\b(computer science|cs degree)\b", jl):
        degrees = [e["degree"] for e in profile.data.get("education", []) if e.get("degree")]
        held = "; ".join(degrees) or "no degree"
        if any(re.search(r"\b(computer science|computing|software engineering)\b", fold(d)) for d in degrees):
            qual.append(Check("degree_field", "pass", f"The posting mentions a CS degree; your Fact bank lists {held}"))
        else:
            qual.append(Check("degree_field", "warn", f"The posting mentions a CS degree; your Fact bank lists {held} "
                                                      "(address via technical experience)"))
    req_gaps = [g for g in gaps if kw[g].get("required") and kw[g]["weight"] >= 2.0]
    if req_gaps:
        qual.append(Check("required_skills", "warn", "Required by the posting but not in your Fact bank: "
                                                     + ", ".join(req_gaps)))
    return qual


def assess(cv_path: Path, jd: str, system: str | None, profile: Profile, tax: Taxonomy, match: dict | None,
           cv_language: str = "en", limits: checks.FileLimits = checks.GENERAL_LIMITS) -> CVAssessment:
    """The tailoring decision for a CV file. `match`: the Job's ATS match of the master CV, with its separate checks
    (None: the posting states no requirement); `limits`: the employer system's CV file limits, for readability."""
    doc = parse(cv_path)
    parsing = parsing_checks(doc, profile)
    cv_f = fold(doc.text)
    kw = {k: v for k, v in jd_keywords(tax, jd).items() if v["category"] not in ("languages", "company_signals")}
    covered, addable, gaps = [], [], []
    for k, v in sorted(kw.items(), key=lambda kv: -kv[1]["weight"]):
        if any(contains_term(cv_f, x) for x in tax.variants(k)):
            covered.append(k)
        elif profile.has(k):
            addable.append(k)
        else:
            gaps.append(k)
    requirements = (match or {}).get("requirements", [])
    surfaceable = [r for r in requirements if r.get("surface")]
    surface = [r["skill"] for r in surfaceable if r["kind"] == "must_have"]
    # the Tailored CV names the surfaceable Must-haves first, then the Nice-to-haves
    addable = list(dict.fromkeys(surface + [r["skill"] for r in surfaceable] + addable))
    knockout = ((match or {}).get("checks") or {}).get("knockout") or {}
    jd_lang = detect_language(jd)
    decision, reasons = _decide(match, surface, ats_match.real_gaps(match),
                                [i for i in knockout.get("items", []) if i["status"] == "fail"],
                                readability_failures(cv_path, parsing, limits), jd_lang, cv_language)
    if gaps:
        reasons.append(f"Not in your Fact bank, so never added: {', '.join(gaps[:8])}.")
    return CVAssessment(decision=decision, reasons=reasons, parsing=parsing, covered=covered, addable=addable,
                        gaps=gaps, qualification=_qualifications(jd, profile, gaps, kw), ats=system or "unknown",
                        file_limits=checks.limits_text(limits.to_dict()), jd_language=jd_lang,
                        ats_match=match["percent"] if match else None, surface=surface)


def readability_failures(cv_path: Path, parsing: list[Check],
                         limits: checks.FileLimits = checks.GENERAL_LIMITS) -> list[Check]:
    """What the CV readability check (checks.py: the parsing checks plus the system's file format and size limits)
    finds this CV failing: each one a risk of the employer's system not scoring it at all."""
    return [Check(i["name"], i["status"], i["detail"])
            for i in checks.readability(cv_path, parsing, limits)["items"] if i["status"] == "fail"]


LANGUAGE_NAMES = {"en": "English", "pt": "Portuguese", "es": "Spanish"}


def _decide(match: dict | None, surface: list[str], gaps: list[dict], knocked_out: list[dict],
            unreadable: list[Check], jd_lang: str, cv_lang: str) -> tuple[str, list[str]]:
    """The tailoring decision and its reasons, in plain words, from the ATS match and its checks only: a real gap or a
    failed knockout needs the Candidate's review; a CV the system may not read, or in another language than the
    posting, gets a custom CV; otherwise the percent and what could be surfaced decide."""
    if gaps:
        return MANUAL, [f"A Must-have your Fact bank can't prove: "
                        + "; ".join(f'{r["skill"]} ("{r["quote"]}")' if r["quote"] else r["skill"] for r in gaps)
                        + ". Decide whether to apply anyway."]
    if knocked_out:
        return MANUAL, ["A knockout requirement your Application answers don't meet: "
                        + "; ".join(f'{checks.KNOCKOUT_LABELS[i["kind"]]} ("{i["quote"]}")' for i in knocked_out)
                        + f". It is {checks.IF_SET}; decide whether to apply anyway."]
    if unreadable:
        return CUSTOM, ["Your CV risks not being read by the employer's system ("
                        + "; ".join(c.detail for c in unreadable)
                        + "), so a clean single-column DOCX will be made."]
    if jd_lang != cv_lang:
        return CUSTOM, [f"The posting is in {LANGUAGE_NAMES.get(jd_lang, jd_lang)} and your CV in "
                        f"{LANGUAGE_NAMES.get(cv_lang, cv_lang)}."]
    percent = match["percent"] if match else None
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
        lines.append(f"- {STATUS_WORDS[c.status]}: {checks.readability_label(c.name)} — {c.detail}")
    return "\n".join(lines)


STATUS_WORDS = {"pass": "OK", "warn": "Warning", "fail": "Problem"}  # a parsing check's status, in the baseline report
