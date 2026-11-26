"""Cover letters only when they add value (required by the form, very high fit, or recommended by the scorer).
Structure follows profile/cover_letter_template.md; content is fact-checked like the CV, rewrites included.

A letter is a draft until the Candidate approves it, and only an approved letter is ever sent (see `Letters`)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from .actions import Refused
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

GUIDANCE = """

The candidate read your last letter and asks for these changes:
<candidate_guidance>
{guidance}
</candidate_guidance>
Follow them only as far as the candidate profile and the job posting support them: never add a fact, number, tool,
title or skill the candidate profile doesn't hold, whatever the guidance says."""


NOT_NEEDED, DRAFT, APPROVED, DROPPED, MISSING = "not_needed", "draft", "approved", "dropped", "missing"
"""A Job's Cover letter states: not needed; a draft waiting for the Candidate; approved by them (the only letter ever
sent); dropped by them (applied to without one); or required by the form but impossible to write (Blocked)."""
SENT = "sent"
"""Once the Job has an Application, its letter went with it: never a draft any more, whatever was recorded (a letter
sent before letters needed approval has no state recorded at all)."""


def state(row) -> str:
    """The Job's Cover letter state. Before the Job has an Application, a letter recorded without the Candidate's
    approval is a draft, however it got there."""
    recorded = row["cover_letter_state"]
    if row["cover_letter"]:
        if row["stage"] == "applied":
            return SENT
        return APPROVED if recorded == APPROVED else DRAFT
    return recorded if recorded in (DROPPED, MISSING) else NOT_NEEDED


class Letters:
    """The Candidate's say over a Job's Cover letter. The CLI and the board call these same operations, so both make
    the same tracker changes and timeline events."""

    def __init__(self, tracker, write):
        self.tracker = tracker
        self.write = write  # (job, guidance) -> the path of a letter written by the AI through the fabrication guard

    def state(self, uid: str) -> str:
        return state(self._job(uid))

    def text(self, uid: str) -> list[str]:
        """The letter's paragraphs, as the Candidate reads them; none when the Job has no letter."""
        return paragraphs(self._job(uid)["cover_letter"])

    def rewrite(self, uid: str, guidance: str = "") -> None:
        """The letter written again by the AI, through the same fabrication guard, following the Candidate's
        guidance when given; it is a new draft. When the AI's letter claims what the Fact bank doesn't hold, or no AI
        can write one, nothing changes and the refusal says why."""
        j = self._changeable(uid)
        try:
            path = self.write(j, guidance or "")
        except Unproven as e:
            raise Refused("The Cover letter wasn't rewritten: what the AI wrote claims what your Fact bank doesn't "
                          f"hold ({'; '.join(e.problems[:3])}). Your letter is unchanged.") from e
        except Exception as e:  # no AI, or no Fact bank yet
            raise Refused(f"The Cover letter wasn't rewritten: {str(e).rstrip('.')}. Nothing changed.") from e
        self.tracker.update_job(j["uid"], cover_letter=str(path), cover_letter_state=DRAFT)
        self.tracker.event(j["uid"], "letter_rewritten", (guidance or "").strip())
        if state(j) == MISSING and j["stage"] == "blocked" and not self.tracker.open_questions(j["uid"]):
            self.tracker.update_job(j["uid"], stage="qualified", notes="")  # the letter it waited on is written
            self.tracker.event(j["uid"], "letter_unblocked", "the required Cover letter is written")

    def approve(self, uid: str) -> None:
        """The Candidate read the draft and approves it: it is the letter sent with the application."""
        j = self._changeable(uid)
        now = state(j)
        if now == APPROVED:
            raise Refused("This Cover letter is already approved.")
        if now != DRAFT:
            raise Refused("This Job has no Cover letter to approve.")
        self.tracker.update_job(j["uid"], cover_letter_state=APPROVED)
        self.tracker.event(j["uid"], "letter_approved", Path(j["cover_letter"]).name)

    def drop(self, uid: str) -> None:
        """The Candidate doesn't want the letter: the Job is applied to without one. Only when the application form
        doesn't require a letter. The file stays where it is; it is just never attached."""
        j = self._changeable(uid)
        if j["cover_letter_required"]:
            raise Refused("The application form requires a Cover letter, so it can't be dropped: approve it, or ask "
                          "for a rewrite.")
        now = state(j)
        if now == DROPPED:
            raise Refused("This Cover letter is already dropped.")
        if now not in (DRAFT, APPROVED):
            raise Refused("This Job has no Cover letter to drop.")
        self.tracker.update_job(j["uid"], cover_letter="", cover_letter_state=DROPPED)
        self.tracker.event(j["uid"], "letter_dropped", Path(j["cover_letter"]).name)

    def _job(self, uid: str):
        j = self.tracker.job(uid)
        if j is None:
            raise Refused("Job not found")
        return j

    def _changeable(self, uid: str):
        """The Job, while its letter can still change: not once its application is sent, nor once it is Closed."""
        j = self._job(uid)
        if j["stage"] == "applied":
            raise Refused("This Job already has an Application: its Cover letter can't change any more.")
        if j["stage"] == "closed":
            raise Refused("This Job is Closed: its Cover letter can't change any more.")
        return j


def paragraphs(path: str | None) -> list[str]:
    """A letter's paragraphs, from its file; none when there is no file, or it can't be read as a document."""
    if not path or not Path(path).is_file():
        return []
    import docx
    try:
        return [p.text for p in docx.Document(path).paragraphs if p.text.strip()]
    except Exception:  # not a document after all (a damaged or foreign file): nothing to show
        return []


def needed(fit_score: int | None, form_requires: bool, recommended: bool, threshold: int) -> tuple[bool, str]:
    if form_requires:
        return True, "application form requires a cover letter"
    if fit_score is not None and fit_score >= threshold:
        return True, f"fit score {fit_score} ≥ {threshold}"
    if recommended:
        return True, "scorer found a strong background/product connection"
    return False, "not required and not high-value enough"


class Unproven(RuntimeError):
    """The AI's letter claimed, twice, what the Fact bank doesn't hold; `problems` says what."""

    def __init__(self, problems: list[str]):
        super().__init__(f"Cover letter failed the fabrication guard twice: {problems[:3]}")
        self.problems = problems


def generate(settings, llm, profile: Profile, tax: Taxonomy, job, guidance: str = "") -> tuple[Path, list[str]]:
    """The Job's Cover letter, written by the AI and checked by the fabrication guard; with `guidance`, rewritten as
    the Candidate asks. Guidance never adds facts: the letter is checked against the Fact bank alone."""
    if not llm.available:
        raise RuntimeError("Cover letters need an LLM (they are never generated from a generic template).")
    company, title, jd = job["company"], job["title"], job["description"]
    allowed = set(company.split()) | set(title.split())
    asked = GUIDANCE.format(guidance=guidance.strip()) if guidance.strip() else ""
    problems: list[str] = []
    data = {}
    for attempt in range(2):
        extra = "" if not problems else f"\n\nFix these issues from your last draft: {problems}"
        data = llm.complete_json(SYSTEM, USER.format(profile=profile.condensed(), company=company, title=title,
                                                     jd=jd[:12000], years=profile.years_pm) + asked + extra)
        body = " ".join([data.get("opening", ""), data.get("career", ""), data.get("tie", "")] +
                        [a.get("title", "") + " " + a.get("body", "") for a in data.get("achievements", [])])
        problems = check_text(body, profile.text, profile, tax, jd, allowed)
        if not problems:
            break
    if problems:
        raise Unproven(problems)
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
