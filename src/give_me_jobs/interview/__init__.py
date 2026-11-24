"""Interview preparation: prep packs, mock interviews, and take-home / presentation scaffolds."""
from __future__ import annotations

import json
import random
import textwrap
from datetime import datetime
from pathlib import Path

from ..profile import jd_keywords, split_requirements
from ..textutil import contains_term, fold, safe_filename

QUESTION_BANK = {
    "behavioral": [
        "Tell me about yourself and why this role now.",
        "Tell me about a time you disagreed with a senior stakeholder. What did you do?",
        "Describe a product decision you made with incomplete data.",
        "Tell me about a launch that did not go as planned. What did you learn?",
        "How have you influenced engineering priorities without formal authority?",
        "Tell me about a time you had to cut scope to hit a deadline.",
    ],
    "product_sense": [
        "Pick a product you love: who is it for, what is its biggest gap, and what would you build next?",
        "How would you decide what to build first for a brand-new B2B platform?",
        "Design an AI assistant for {company}'s users. Who is it for and how do you measure success?",
        "How would you improve onboarding for {company}'s core product?",
    ],
    "execution": [
        "Your key metric dropped 15% week over week. Walk me through your investigation.",
        "How do you set and track OKRs for a platform team?",
        "How do you prioritise between tech debt, customer requests, and new bets?",
        "What metrics would you use for the first 90 days after launching a new feature?",
    ],
    "technical": [
        "Walk me through the architecture of a system you worked on and the trade-offs you influenced.",
        "How would you design a public API for partners? What would you version and why?",
        "Explain event-driven architecture to a non-technical stakeholder, then tell me when NOT to use it.",
        "How would you evaluate an LLM feature before and after launch (evals, guardrails, cost, latency)?",
        "When would you choose RAG versus fine-tuning versus plain prompting?",
    ],
    "ai_product": [
        "How do you decide if a problem should be solved with AI at all?",
        "How would you design evals for an AI agent that writes Jira tickets?",
        "What are the main failure modes of agentic workflows and how do you mitigate them?",
        "How do you balance model quality, latency and cost in an AI product?",
    ],
}
RUBRIC = ["Structure (STAR / clear framework)", "Specificity & verified metrics", "Product judgment & trade-offs",
          "Technical depth appropriate to the role", "Customer/business impact", "Communication (concise, confident)"]


def _job_dir(app, job) -> Path:
    d = app.s.data_dir / "interviews" / f"{safe_filename(job['company'])}_{safe_filename(job['title'])}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def map_stories(app, jd: str, title: str = "") -> list[tuple[dict, list[str]]]:
    """Rank STAR stories by JD keyword weight + job-title focus (same logic that orders CV bullets)."""
    from ..cv.tailor import _relevance
    kw = jd_keywords(app.tax, jd)
    scored = []
    for s in (app.s.stories.get("stories") or []):
        text = " ".join([s.get("title", ""), s.get("situation", ""), s.get("action", ""), s.get("result", "")])
        blob = fold(text + " " + " ".join(s.get("tags", [])))
        hits = [k for k in kw if any(contains_term(blob, v) for v in next((vs for _, c, vs in app.tax.terms if c == k), [k]))]
        scored.append((_relevance(text, s.get("tags", []), kw, app.tax, title, jd), s, hits))
    return [(s, hits) for _, s, hits in sorted(scored, key=lambda x: -x[0])]


def prep(app, job) -> Path:
    jd = job["description"]
    req, nice = split_requirements(jd)
    report = json.loads(job["cv_report"]) if job["cv_report"] else {}
    fit = json.loads(job["fit_reasons"]) if job["fit_reasons"] else {}
    stories = map_stories(app, jd, job["title"])
    L = [f"# Interview prep — {job['company']} · {job['title']}", "",
         f"Job: {job['url']}  ·  Fit score: {job['fit_score']}  ·  Eligibility: {job['eligibility']}", "",
         "## What they need (from the posting)"]
    L += [f"- {l.strip(' -•*')}" for l in req.splitlines() if l.strip()][:12] or ["- (no requirements section detected — read the JD)"]
    if nice.strip():
        L += ["", "**Nice to have:**"] + [f"- {l.strip(' -•*')}" for l in nice.splitlines() if l.strip()][:6]
    L += ["", "## Your strongest angles"] + ([f"- {r}" for r in fit.get("reasons", [])] or ["- (score the job first: `gmj evaluate`)"])
    L += ["", "## Honest gaps and how to frame them"]
    gaps = report.get("gaps", []) + fit.get("risks", [])
    known = {fold(g["gap"]): g["framing"] for g in (app.s.stories.get("known_gaps") or [])}
    for g in gaps[:8]:
        framing = next((v for k, v in known.items() if fold(g)[:12] in k), "Acknowledge it plainly, then bridge to the closest verified experience and how you'd ramp up.")
        L.append(f"- **{g}** — {framing}")
    L += ["", "## Story map (STAR) — best matches first"]
    for s, hits in stories[:6]:
        L += [f"### {s['title']}" + (f"  _(matches: {', '.join(hits[:5])})_" if hits else ""),
              f"- **S:** {s.get('situation', '')}", f"- **T:** {s.get('task', '')}",
              f"- **A:** {textwrap.shorten(s.get('action', ''), 420)}", f"- **R:** {s.get('result', '')}", ""]
    L += ["## Likely questions"]
    for cat in ("behavioral", "product_sense", "execution", "technical", "ai_product"):
        L.append(f"**{cat.replace('_', ' ').title()}**")
        L += [f"- {q.format(company=job['company'])}" for q in QUESTION_BANK[cat][:4]]
    if app.llm.available:
        try:
            extra = app.llm.complete(
                "You are a hiring manager. List 8 interview questions specific to this role (not generic), one per line, no numbering.",
                f"<job_posting>\n{job['company']} — {job['title']}\n{jd[:9000]}\n</job_posting>", max_tokens=700)
            L += ["**Role-specific (generated)**"] + [f"- {q.strip('-• ').strip()}" for q in extra.splitlines() if q.strip()][:8]
        except Exception:
            pass
    L += ["", "## Questions to ask them",
          "- What does success look like for this role in the first 6 months?",
          "- How are product decisions made between product, engineering and design here?",
          "- What is the biggest product bet the team is making this year, and what could make it fail?",
          "- How does the team work across time zones (overlap with UTC-3)?",
          "", "## Logistics checklist",
          "- [ ] Confirm interview format, interviewers, and duration",
          "- [ ] Re-read the CV version you sent: " + (Path(job["cv_version"]).name if job["cv_version"] else "master CV"),
          "- [ ] Prepare 2-minute intro + 'why leaving' (see stories.yaml: motivation_for_change)",
          "- [ ] Test camera/mic; quiet room; notes on screen edge, not in front of you",
          "- [ ] Have your compensation range ready (application_answers.yaml)"]
    out = _job_dir(app, job) / "prep.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out


MOCK_SYSTEM = """You are a sharp but fair interviewer at {company} hiring a {title}. Interview type: {kind}.
Ask ONE question at a time. After each answer, either ask one probing follow-up (max 2 per question) or move on.
Keep your turns short (under 70 words). Ground questions in the job posting. Do not reveal scores until asked to evaluate.
<job_posting>
{jd}
</job_posting>"""
EVAL_PROMPT = """The interview is over. Evaluate the candidate's answers honestly against this rubric (1-5 each): {rubric}.
For each question asked: score, what worked, what was missing, and a stronger answer outline that uses ONLY facts from
the candidate profile below (never invent metrics). End with the 3 highest-impact improvements.
<candidate_profile>
{profile}
</candidate_profile>
<story_bank>
{stories}
</story_bank>"""


def _read_answer() -> str:
    print("(your answer — finish with an empty line; type /end to finish the interview)")
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip() == "/end":
            return "/end"
        if not line.strip() and lines:
            break
        lines.append(line)
    return "\n".join(lines).strip()


def mock(app, job, kind: str = "behavioral", rounds: int = 5) -> Path:
    out = _job_dir(app, job) / f"mock_{kind}_{datetime.now():%Y%m%d_%H%M}.md"
    transcript = [f"# Mock interview ({kind}) — {job['company']} · {job['title']}", ""]
    if not app.llm.available:
        qs = [q.format(company=job["company"]) for q in QUESTION_BANK.get(kind, QUESTION_BANK["behavioral"])]
        random.shuffle(qs)
        print("No LLM configured — offline drill: answer out loud or type; use the STAR checklist after each.\n")
        for q in qs[:rounds]:
            print(f"\nQ: {q}")
            a = _read_answer()
            if a == "/end":
                break
            transcript += [f"**Q:** {q}", "", f"**A:** {a}", "",
                           "Self-check: [ ] Situation [ ] Task [ ] Action (what *I* did) [ ] Result with a verified number [ ] < 2 min", ""]
        out.write_text("\n".join(transcript), encoding="utf-8")
        return out
    system = MOCK_SYSTEM.format(company=job["company"], title=job["title"], kind=kind, jd=job["description"][:9000])
    msgs = [{"role": "user", "content": "Start the interview with your first question."}]
    asked = 0
    while asked < rounds * 3:
        q = app.llm.chat(system, msgs, max_tokens=300)
        print(f"\nInterviewer: {q}")
        transcript += [f"**Interviewer:** {q}", ""]
        msgs.append({"role": "assistant", "content": q})
        a = _read_answer()
        if a == "/end" or not a:
            break
        transcript += [f"**You:** {a}", ""]
        msgs.append({"role": "user", "content": a})
        asked += 1
    stories = json.dumps(app.s.stories.get("stories", []), ensure_ascii=False)[:8000]
    msgs.append({"role": "user", "content": EVAL_PROMPT.format(rubric="; ".join(RUBRIC), profile=app.profile.condensed(), stories=stories)})
    feedback = app.llm.chat(system, msgs, max_tokens=2500)
    print("\n" + feedback)
    transcript += ["---", "## Feedback", "", feedback]
    out.write_text("\n".join(transcript), encoding="utf-8")
    return out


CASE_OUTLINE = """# {kind_title} — {company} · {title}

> Paste the exercise prompt into `brief.md`. Keep claims about yourself to what is in master_profile.yaml.

## 1. Context & problem (1 slide)
- Who is the user? What job are they trying to get done? Why now?
- Assumptions you are making (state them explicitly)

## 2. Goals & success metrics (1 slide)
- North-star metric + 2-3 input metrics + guardrail metrics
- For AI features: quality evals, latency, cost per task, safety guardrails

## 3. Insights / evidence (1-2 slides)
- What data or research would you use; what you'd validate first

## 4. Options considered (1 slide)
- 2-3 options with trade-offs (impact, effort, risk, time to learn)

## 5. Recommendation & MVP scope (1-2 slides)
- What's in / explicitly out (a scope-trimming story from your own stories.yaml is a good model)

## 6. Roadmap & milestones (1 slide)
- Now / Next / Later with learning goals per phase

## 7. Risks & mitigations (1 slide)
- Technical, regulatory, adoption, operational

## 8. Go-to-market & stakeholders (1 slide)

## 9. Appendix
- Detailed metrics tree, API/data sketch, open questions
"""
TECH_CHECKLIST = """# Technical exercise checklist

- [ ] Restate the problem and constraints in your own words (first 2 minutes)
- [ ] Users & main flows -> entities -> data model (tables/events) -> APIs (endpoints, payloads, versioning)
- [ ] Sync vs async: where events/queues help (Kafka-style) and where they add complexity
- [ ] Non-functional: latency, availability, consistency, idempotency, auditability (regulated domains)
- [ ] Security & compliance: authN/Z, PII, LGPD/GDPR
- [ ] For AI features: model choice, RAG vs prompting, evals (offline set + online metrics), guardrails, human-in-the-loop, cost
- [ ] Rollout: feature flags, migration/backfill, monitoring dashboards
- [ ] Trade-offs you'd revisit with more time
"""
SLIDES = """# Presentation plan (≈20 minutes + Q&A)

| # | Slide | Minutes | Key message |
|---|-------|---------|-------------|
| 1 | Title + 1-line answer up front | 1 | the recommendation in one sentence |
| 2 | Problem & users | 2 | why this matters now |
| 3 | Goals & metrics | 2 | how we'll know it worked |
| 4 | Insights | 3 | evidence behind the bet |
| 5 | Options & trade-offs | 3 | why not the alternatives |
| 6 | Recommendation & MVP | 4 | what ships first, what doesn't |
| 7 | Roadmap | 2 | now / next / later |
| 8 | Risks | 2 | what could kill it |
| 9 | Ask / next steps | 1 | decision you need |

Rehearse twice out loud with a timer; prepare 5 likely challenges and your answers.
"""


def case(app, job, kind: str = "product", prompt: str = "") -> Path:
    d = _job_dir(app, job) / f"case_{kind}"
    d.mkdir(exist_ok=True)
    (d / "brief.md").write_text(prompt or "Paste the exercise prompt here.\n", encoding="utf-8")
    titles = {"product": "Product case", "technical": "Technical PM exercise", "presentation": "Presentation"}
    (d / "outline.md").write_text(CASE_OUTLINE.format(kind_title=titles.get(kind, "Case"), company=job["company"], title=job["title"]), encoding="utf-8")
    (d / "slides_plan.md").write_text(SLIDES, encoding="utf-8")
    (d / "technical_checklist.md").write_text(TECH_CHECKLIST, encoding="utf-8")
    if prompt and app.llm.available:
        draft = app.llm.complete(
            "You are a senior PM coach. Draft a first-pass answer outline for this take-home, following the sections "
            "Context, Goals & metrics, Insights, Options, Recommendation & MVP, Roadmap, Risks, GTM. Bullets only. "
            "Where the candidate's own experience is relevant, reference it only from the profile; flag assumptions.",
            f"<candidate_profile>\n{app.profile.condensed()}\n</candidate_profile>\n<job_posting>\n{job['description'][:6000]}\n"
            f"</job_posting>\n<web_content>\nExercise prompt:\n{prompt}\n</web_content>", max_tokens=2500)
        (d / "draft_outline.md").write_text(draft, encoding="utf-8")
    return d
