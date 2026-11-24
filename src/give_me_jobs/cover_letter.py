"""Cover letters only when they add value (required by the form, very high fit, or recommended by the scorer).
Structure follows profile/cover_letter_template.md; content is fact-checked like the CV."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from .cv.guard import check_text
from .cv.render import render_letter
from .cv.tailor import output_name
from .profile import Profile, Taxonomy
from .textutil import safe_filename

SYSTEM = """You write concise, credible cover letters for a Product Manager. Sound like a thoughtful human, not an AI:
no clichés ("I am thrilled", "passionate", "proven track record", "in today's fast-paced"), no em-dash chains,
no flattery. Use ONLY facts from the candidate profile; keep every number exactly as written. Mention the company's
product/mission ONLY using what the job posting itself says — never invent knowledge, relationships or prior contact.
Do not repeat the CV verbatim; connect 2 achievements to the role's real needs."""

USER = """<candidate_profile>
{profile}
</candidate_profile>

<job_posting>
{company} — {title}
{jd}
</job_posting>

Follow this structure (from the candidate's own template):
1. opening (2-3 sentences): profession, {years}+ years, field, and a concrete connection to what the posting says the company/product does
2. career paragraph (2-3 sentences) with one specific verified example
3. the heading line "And what specifically can I bring to {company} as a {title}?"
4. two key achievements, each with a short title and 2-3 sentences (challenge -> action -> verified result)
5. one sentence tying both to the role
Max 330 words for parts 1-5.

Return JSON: {{"opening": str, "career": str, "achievements": [{{"title": str, "body": str}}, {{"title": str, "body": str}}], "tie": str}}"""


def needed(fit_score: int | None, form_requires: bool, recommended: bool, threshold: int) -> tuple[bool, str]:
    if form_requires:
        return True, "application form requires a cover letter"
    if fit_score is not None and fit_score >= threshold:
        return True, f"fit score {fit_score} ≥ {threshold}"
    if recommended:
        return True, "scorer found a strong background/product connection"
    return False, "not required and not high-value enough"


def generate(settings, llm, profile: Profile, tax: Taxonomy, job) -> tuple[Path, list[str]]:
    if not llm.available:
        raise RuntimeError("Cover letters need an LLM (they are never generated from a generic template).")
    company, title, jd = job["company"], job["title"], job["description"]
    allowed = set(company.split()) | set(title.split())
    problems: list[str] = []
    data = {}
    for attempt in range(2):
        extra = "" if not problems else f"\n\nFix these issues from your last draft: {problems}"
        data = llm.complete_json(SYSTEM, USER.format(profile=profile.condensed(), company=company, title=title,
                                                     jd=jd[:12000], years=profile.years_pm) + extra)
        body = " ".join([data.get("opening", ""), data.get("career", ""), data.get("tie", "")] +
                        [a.get("title", "") + " " + a.get("body", "") for a in data.get("achievements", [])])
        problems = check_text(body, profile.text, profile, tax, jd, allowed)
        if not problems:
            break
    if problems:
        raise RuntimeError(f"Cover letter failed the fabrication guard twice: {problems[:3]}")
    c = profile.data["contact"]
    paras = [("center_bold", c["full_name"]), ("center", c.get("headline", "")),
             ("center", " | ".join([c.get("location", ""), c.get("linkedin", "").replace("https://www.", ""), c.get("phone", ""), c.get("email", "")])),
             ("bold", f"Applying for {title}"), ("normal", date.today().strftime("%B %d, %Y")),
             ("normal", f"Dear {company} hiring team,"), ("normal", data["opening"]), ("normal", data["career"]),
             ("bold", f"And what specifically can I bring to {company} as a {title}?")]
    for a in data.get("achievements", [])[:2]:
        paras += [("italic", a["title"]), ("normal", a["body"])]
    paras += [("normal", data["tie"]),
              ("normal", f"If this letter has sparked your interest, I would love to continue the conversation. "
                         f"You can contact me at {c['email']} or on {c['phone']}."),
              ("normal", "Kind regards,"), ("normal", c["full_name"])]
    out_dir = settings.root / settings.get("cv.output_dir", "data/applications") / safe_filename(company)
    path = render_letter(paras, out_dir / output_name(company, title, "CoverLetter"))
    return path, ["generated with fabrication guard: OK"]
