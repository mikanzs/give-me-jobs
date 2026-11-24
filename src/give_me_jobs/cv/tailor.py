"""Build a job-specific CV from the fact bank. Deterministic for LIGHT optimisation, LLM-assisted for CUSTOM CVs.
Every bullet keeps a pointer to its source bullet; anything that fails the fabrication guard is reverted."""
from __future__ import annotations

import copy
import json
import logging
import re
from datetime import date
from pathlib import Path

from ..profile import Profile, Taxonomy, jd_keywords
from ..textutil import contains_term, fold, safe_filename
from .ats import CUSTOM, LIGHT
from .guard import check_text
from .render import render_cv, to_pdf

log = logging.getLogger("gmj.tailor")
CAT_FOR = {"pm": "Product Management", "ai": "AI & Automation", "technical": "Domain & Technical",
           "domain": "Domain & Technical", "tools": "Tools & Methods"}


def base_cv(profile: Profile) -> dict:
    d = profile.data
    return {
        "contact": d["contact"], "headline": d["contact"].get("headline"),
        "summary": (d.get("summaries") or {}).get("default", ""),
        "experience": [{"company": e["company"], "location": e.get("location", ""), "blurb": e.get("blurb", ""),
                        "roles": [{"id": r["id"], "title": r["title"], "start": r["start"], "end": r["end"],
                                   "bullets": [b["text"] for b in r["bullets"]],
                                   "bullet_ids": [b["id"] for b in r["bullets"]]} for r in e["roles"]]}
                       for e in d["experience"]],
        "skills": copy.deepcopy(d.get("skills", {})), "education": d.get("education", []),
        "certifications": d.get("certifications", []), "languages": d.get("languages", {}), "changes": [],
    }


FOCUS = [  # (pattern in the job title, bullet tags/text that prove it, boost)
    (r"\b(ai|ml|genai|gen ai|llm|machine learning|agents?)\b", {"ai", "agents", "automation", "prompt-engineering"}, 6.0),
    (r"\bbuilder\b", {"ai", "0-to-1", "prototyping", "design", "mvp"}, 4.0),
    (r"\b(payments?|fintech|banking|financial|capital markets?|trading)\b", {"fintech", "trading", "capital-markets", "regulated"}, 3.0),
    (r"\bplatform\b", {"platform", "api", "event-driven", "data-contracts"}, 3.0),
    (r"\b(technical|api|developer)\b", {"technical", "api", "event-driven", "database", "microservices", "developer-tools"}, 3.0),
    (r"\b(data|analytics)\b", {"data", "sql", "performance"}, 3.0),
    (r"\bgrowth\b", {"launch", "gtm", "impact"}, 3.0),
]


def _relevance(text: str, tags: list[str], kw: dict, tax: Taxonomy, title: str = "", jd: str = "") -> float:
    """JD keyword weights found in the bullet text + small credit for curated tags present in the JD
    + a focus boost when the bullet proves what the job title is about (e.g. AI bullets for an 'AI Platform' role)."""
    f = fold(text)
    score = 0.0
    for canon, v in kw.items():
        variants = next((vs for _, c, vs in tax.terms if c == canon), [canon])
        if any(contains_term(f, x) for x in variants):
            score += v["weight"]
    j = fold(jd)
    score += 0.5 * sum(1 for tag in tags if j and contains_term(j, fold(tag).replace("-", " ")))
    t = fold(title)
    for pat, proof, boost in FOCUS:
        if t and re.search(pat, t) and (proof & set(tags) or any(contains_term(f, p.replace("-", " ")) for p in proof)):
            score += boost
    return score


def light_optimize(profile: Profile, tax: Taxonomy, jd: str, addable: list[str], title: str = "") -> dict:
    cv = base_cv(profile)
    kw = jd_keywords(tax, jd)
    by_id = {b.id: b for b in profile.bullets}
    for exp in cv["experience"]:
        for role in exp["roles"]:
            pairs = list(zip(role["bullet_ids"], role["bullets"]))
            ranked = sorted(pairs, key=lambda p: -_relevance(p[1], by_id[p[0]].tags, kw, tax, title, jd))  # stable for ties
            if [p[0] for p in ranked] != role["bullet_ids"]:
                cv["changes"].append(f"reordered bullets for {role['title']} by relevance")
            role["bullet_ids"], role["bullets"] = [p[0] for p in ranked], [p[1] for p in ranked]
    for cat, items in cv["skills"].items():
        cv["skills"][cat] = sorted(items, key=lambda s: -_relevance(s, [], kw, tax, title))
    cv["skills"] = dict(sorted(cv["skills"].items(), key=lambda kv: -sum(_relevance(s, [], kw, tax, title) for s in kv[1])))
    added = []
    for term in addable[:5]:  # only verified equivalents reach this list
        cat = next((c for c, canon, _ in tax.terms if canon == term), "pm")
        target = CAT_FOR.get(cat, "Product Management")
        bucket = cv["skills"].setdefault(target, [])
        if term not in bucket:
            bucket.insert(0, term)
            added.append(term)
    if added:
        cv["changes"].append(f"surfaced verified keywords in Skills: {', '.join(added)}")
    cv["changes"].append("reordered skills by relevance")
    return cv


TAILOR_SYSTEM = """You tailor a CV to a job WITHOUT inventing anything.
Rules: use only facts from the candidate profile; keep every number exactly as written; do not add tools, skills,
metrics, employers, titles or responsibilities that are not in the profile; job titles stay exactly the same;
you may reorder, shorten, and rephrase bullets to use the job's terminology when the meaning is identical;
write in clear, human, specific English (no buzzword stacking, no em-dash chains)."""

TAILOR_USER = """<candidate_profile>
{profile}
</candidate_profile>

<job_posting>
{company} — {title}
{jd}
</job_posting>

Keywords the candidate truthfully has and should surface: {addable}
Gaps that must NOT be claimed: {gaps}

Return JSON:
{{"summary": "3-4 sentences, max 75 words, aimed at this role",
  "roles": {{"<role_id>": [{{"source_id": "<bullet id>", "text": "rewritten bullet"}}, ...]}},
  "skills": {{"<existing category>": ["skill", ...]}}}}
Include every role_id from the profile; keep 2+ bullets per role; order bullets by relevance."""


def llm_customize(llm, profile: Profile, tax: Taxonomy, company: str, title: str, jd: str,
                  addable: list[str], gaps: list[str]) -> dict:
    cv = light_optimize(profile, tax, jd, addable, title)
    data = llm.complete_json(TAILOR_SYSTEM, TAILOR_USER.format(profile=profile.condensed(), company=company,
                                                               title=title, jd=jd[:12000], addable=addable or "none",
                                                               gaps=gaps or "none"))
    by_id = {b.id: b for b in profile.bullets}
    allowed_extra = set(company.split()) | set(title.split())
    reverted = 0
    for exp in cv["experience"]:
        for role in exp["roles"]:
            proposed = (data.get("roles") or {}).get(role["id"]) or []
            new_ids, new_txt = [], []
            for item in proposed:
                sid, txt = item.get("source_id"), (item.get("text") or "").strip()
                if sid not in role["bullet_ids"] or sid in new_ids or not txt:
                    continue
                v = check_text(txt, by_id[sid].text, profile, tax, jd, allowed_extra)
                if v:
                    reverted += 1
                    cv["changes"].append(f"reverted {sid}: {v[0]}")
                    txt = by_id[sid].text
                new_ids.append(sid)
                new_txt.append(txt)
            if len(new_ids) >= 2:
                role["bullet_ids"], role["bullets"] = new_ids, new_txt
    summary = (data.get("summary") or "").strip()
    if summary:
        v = check_text(summary, profile.text, profile, tax, jd, allowed_extra)
        if v:
            cv["changes"].append(f"kept master summary (LLM summary failed guard: {v[0]})")
        else:
            cv["summary"] = summary
            cv["changes"].append("rewrote summary for the role")
    allowed_skills = {fold(s) for s in profile.skills} | {fold(a) for a in addable}
    for cat, items in (data.get("skills") or {}).items():
        if cat in cv["skills"]:
            keep = [s for s in items if fold(s) in allowed_skills]
            rest = [s for s in cv["skills"][cat] if s not in keep]
            cv["skills"][cat] = keep + rest
    cv["changes"].append(f"LLM rewrite: {reverted} bullet(s) reverted by the fabrication guard")
    return cv


def output_name(company: str, position: str, kind: str = "CV", ext: str = "docx") -> str:
    return f"{safe_filename(company)}_{safe_filename(position)}_{kind}_{date.today().isoformat()}.{ext}"


def build(settings, llm, profile: Profile, tax: Taxonomy, job, assessment) -> tuple[Path, list[str], dict | None]:
    """Returns (cv_path, change_log, the Tailored CV's content). READY -> master CV untouched (no content);
    MANUAL -> raises."""
    decision = assessment.decision
    if decision == "READY":
        return settings.path("master_cv"), ["master CV used unchanged"], None
    if decision == "MANUAL_REVIEW":
        raise ValueError("CV assessment requires manual review: " + "; ".join(assessment.reasons))
    if decision == CUSTOM and llm.available:
        cv = llm_customize(llm, profile, tax, job["company"], job["title"], job["description"],
                           assessment.addable, assessment.gaps)
    else:
        cv = light_optimize(profile, tax, job["description"], assessment.addable, job["title"])
        if decision == CUSTOM:
            cv["changes"].append("a custom CV was decided but no AI is configured: produced a light optimisation — "
                                 "review it before applying")
    out_dir = settings.root / settings.get("cv.output_dir", "data/applications") / safe_filename(job["company"])
    path = render_cv(cv, out_dir / output_name(job["company"], job["title"]))
    if settings.get("cv.render_pdf"):
        to_pdf(path)
    (path.with_suffix(".changes.txt")).write_text("\n".join(cv["changes"]), encoding="utf-8")
    path.with_suffix(".json").write_text(json.dumps(cv, ensure_ascii=False, default=str), encoding="utf-8")
    return path, cv["changes"], cv


def content(cv_path) -> dict | None:
    """A Tailored CV's content as `build` made it (kept next to the file, so its ATS match can be worked out again),
    or None for a CV it didn't make."""
    saved = Path(cv_path).with_suffix(".json")
    return json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else None


__all__ = ["build", "content", "light_optimize", "llm_customize", "base_cv", "output_name", "LIGHT", "CUSTOM"]
