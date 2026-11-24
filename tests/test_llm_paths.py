"""LLM-dependent paths, exercised with a fake model to prove the fabrication guard holds."""

import docx
import pytest

from give_me_jobs import cover_letter
from give_me_jobs.cv.tailor import llm_customize
from give_me_jobs.scoring import llm_score


class FakeLLM:
    available = True

    def __init__(self, payload):
        self.payload = payload

    def complete_json(self, system, user, **kw):
        return self.payload if isinstance(self.payload, dict) else self.payload.pop(0)

    def complete(self, *a, **kw):
        return "ok"


def test_custom_cv_reverts_fabricated_bullets(app, sample_jobs):
    job = sample_jobs[0]
    payload = {
        "summary": "Senior Product Manager with 12 years building SaaS platforms.",      # 12 + SaaS are fabricated
        "roles": {"arp_spm": [
            {"source_id": "arp_spm_1", "text": "Built Claude agents that pre-screen merchant onboarding cases, cutting risk review time from 3 days to 4 hours."},
            {"source_id": "arp_spm_2", "text": "Automated chargeback triage with AI agents, saving 95% of analyst time using Snowflake."},  # fabricated
        ]},
        "skills": {"AI & Automation": ["AI Agents", "Kubernetes", "Claude"]},           # Kubernetes not in bank
    }
    cv = llm_customize(FakeLLM(payload), app.profile, app.tax, job.company, job.title, job.description + " Snowflake", [], ["SaaS"])
    role = cv["experience"][0]["roles"][0]
    assert role["bullets"][0].startswith("Built Claude agents that pre-screen")
    assert role["bullets"][1] == next(b.text for b in app.profile.bullets if b.id == "arp_spm_2")  # reverted
    assert cv["summary"] == app.profile.data["summaries"]["default"]                              # kept master
    assert "Kubernetes" not in cv["skills"]["AI & Automation"]


def test_llm_eligibility_quote_must_exist(app, sample_jobs):
    job = sample_jobs[8]  # TimeZoneCo: remote, no explicit Brazil
    fake = FakeLLM({"scores": {k: 10 for k in ["pm_responsibilities", "experience_seniority", "technical_domain",
                                                "ai_data_software", "company_strategy", "language_collaboration"]},
                    "remote_eligibility": "yes", "eligibility_quote": "We hire anywhere in Brazil and LATAM."})  # invented
    fit = llm_score(fake, app.profile, job.company, job.title, job.location, job.description, app.fit_prefs)
    assert fit.eligibility_verdict == "unclear" and fit.eligibility_quote == ""
    assert fit.parts["company_strategy"] == 10 and fit.total == 60


def test_cover_letter_guarded(app, sample_jobs, tmp_path):
    job = {"company": "Acme AI", "title": "Senior Product Manager, AI Platform", "description": sample_jobs[0].description}
    good = {"opening": "As a Product Manager with 8+ years in fintech and payments, I was drawn to how Acme AI automates back-office workflows with LLM agents.",
            "career": "At Arara Pagamentos I launched instant payouts over Pix, processing R$ 4.2 billion in the first year.",
            "achievements": [{"title": "AI agents that shortened risk reviews", "body": "I built Claude agents that cut merchant risk reviews from 3 days to 4 hours."},
                             {"title": "Payouts platform from pilot to general availability", "body": "I led the payouts API platform to general availability as the team grew to 11."}],
            "tie": "Both show how I ship agentic workflows in regulated B2B products."}
    path, _ = cover_letter.generate(app.s, FakeLLM(good), app.profile, app.tax, job)
    text = "\n".join(p.text for p in docx.Document(str(path)).paragraphs)
    assert "And what specifically can I bring to Acme AI as a Senior Product Manager, AI Platform?" in text
    assert path.name.startswith("AcmeAI_SeniorProductManagerAIPlatform_CoverLetter_")
    bad = dict(good, career="I grew revenue 300% at a SaaS unicorn.")
    with pytest.raises(RuntimeError):
        cover_letter.generate(app.s, FakeLLM([bad, bad]), app.profile, app.tax, job)


def test_cover_letter_rules():
    assert cover_letter.needed(70, True, False, 85)[0]
    assert cover_letter.needed(88, False, False, 85)[0]
    assert not cover_letter.needed(78, False, False, 85)[0]
