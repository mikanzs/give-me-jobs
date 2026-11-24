"""Fit evidence: each strength is backed by the posting's own words next to the Fact bank bullet that proves them,
and each gap says whether it is missing from the CV or only unproven by the Fact bank."""
from datetime import date, timedelta

import yaml

from give_me_jobs.explanation import fit_of
from give_me_jobs.models import Job
from helpers import gmj_in_process

POSTING = """Ledgerly builds payout APIs for online merchants.

What you'll do
- Own the roadmap for our payouts API platform.
- Run discovery with merchants and write PRDs.

Requirements
- 5+ years of product management in B2B SaaS.
- Experience with Kafka or other event-driven systems.
- Familiarity with RAG and evals.
- Hands-on experience with generative AI.

We are remote-first and hire across Latin America, including Brazil."""


def _ledgerly(app) -> str:
    """A fictional Job, scored by the rules: its uid."""
    job = Job(source="greenhouse", external_id="ledgerly-1", company="Ledgerly",
              title="Senior Product Manager, Payments API", url="https://example.com/ledgerly/1",
              description=POSTING, location="Remote - LATAM", workplace="remote",
              published_at=(date.today() - timedelta(days=2)).isoformat())
    app.ingest([job])
    app.evaluate()
    return job.uid


def _bullets(workspace) -> dict[str, str]:
    """The example candidate's Fact bank bullets: id -> text."""
    bank = yaml.safe_load((workspace / "profile" / "master_profile.yaml").read_text(encoding="utf-8"))
    return {b["id"]: b["text"] for exp in bank["experience"] for role in exp["roles"] for b in role["bullets"]}


def test_each_strength_is_backed_by_the_postings_words_and_a_fact_bank_bullet(app, workspace):
    fit = fit_of(app.tracker.job(_ledgerly(app)))

    domain = next(s for s in fit["strengths"] if s["component"] == "technical_domain")
    assert domain["evidence"] == [
        {"quote": "Ledgerly builds payout APIs for online merchants.", "bullet_id": "arp_spm_3"},
        {"quote": "Own the roadmap for our payouts API platform.", "bullet_id": "arp_spm_3"},
        {"quote": "Experience with Kafka or other event-driven systems.", "bullet_id": "arp_spm_5"}]
    bullets = _bullets(workspace)
    for pair in (pair for s in fit["strengths"] for pair in s["evidence"]):
        assert pair["quote"] in POSTING and pair["bullet_id"] in bullets


def test_a_gap_is_unproven_when_the_fact_bank_lists_it_without_proof_and_not_in_cv_when_absent(app):
    fit = fit_of(app.tracker.job(_ledgerly(app)))

    # SaaS: a verified equivalent with no bullets; RAG and Evals: skills no bullet proves; generative AI: nowhere.
    # Everything else the posting asks for (APIs, Platform, Kafka, B2B, the roadmap, PRDs...) a bullet proves.
    assert {g["term"]: g["kind"] for g in fit["gaps"]} == {
        "RAG": "unproven", "Evals": "unproven", "SaaS": "unproven", "Generative AI": "not_in_cv"}


class FakeAI:
    """An available AI answering every scoring request with the same payload."""
    available, unavailable_reason = True, None

    def __init__(self, payload):
        self.payload = payload

    def complete_json(self, system, user, **kw):
        return self.payload


AI_SCORES = {  # 81 in total, strong on ownership; it cites one real pair, one invented quote and one unknown bullet
    "scores": {"pm_responsibilities": 23, "experience_seniority": 18, "technical_domain": 15, "ai_data_software": 10,
               "company_strategy": 7, "language_collaboration": 8},
    "top_reasons": [{"component": "pm_responsibilities", "text": "you have owned a payouts API roadmap",
                     "evidence": [{"quote": "own the roadmap for our  payouts API platform", "bullet_id": "arp_spm_3"},
                                  {"quote": "Lead a team of 50 engineers", "bullet_id": "arp_spm_3"},
                                  {"quote": "Run discovery with merchants", "bullet_id": "arp_xyz_9"}]}],
    "risks": [], "unmet_mandatory": [], "remote_eligibility": "unclear", "eligibility_quote": "",
}


def test_ai_scoring_keeps_only_evidence_quoted_from_the_posting_and_bullets_in_the_fact_bank(app):
    uid = _ledgerly(app)
    rules = fit_of(app.tracker.job(uid))
    app.llm = FakeAI(AI_SCORES)
    app.evaluate([uid], force=True)

    ai = fit_of(app.tracker.job(uid))

    assert ai["method"] == "ai"
    ownership = next(s for s in ai["strengths"] if s["component"] == "pm_responsibilities")
    # the real pair, in the posting's own words; the invented quote and the unknown bullet are gone
    assert ownership["evidence"] == [{"quote": "Own the roadmap for our payouts API platform", "bullet_id": "arp_spm_3"}]
    assert ai["gaps"] == rules["gaps"]

    shown = gmj_in_process("show", uid[:8]).output
    assert "Lead a team of 50 engineers" not in shown and "arp_xyz_9" not in shown


def test_show_puts_the_postings_words_next_to_the_fact_bank_bullet_and_names_each_kind_of_gap(app):
    shown = gmj_in_process("show", _ledgerly(app)[:8])

    assert shown.exit_code == 0, shown.output
    lines = [line.strip() for line in shown.output.splitlines()]
    domain = lines.index("+ Technical and domain alignment: in both the posting and your CV: "
                         "APIs, Platform, Event-driven Architecture, B2B")
    assert lines[domain + 3:domain + 5] == [
        'The posting: "Own the roadmap for our payouts API platform."',
        'Your Fact bank (arp_spm_3): "Led the payouts API platform from pilot to general availability, growing the '
        'team from 4 to 11 people across engineering, design and data."']
    assert "- Technical and domain alignment: required by the posting, not proven by your Fact bank: SaaS" in lines
    assert "Not in your CV: Generative AI" in lines
    assert "You may have it, but your Fact bank doesn't prove it: RAG, Evals, SaaS" in lines
    assert "not_in_cv" not in shown.output and "unproven" not in shown.output


def test_a_quote_the_posting_no_longer_contains_is_never_shown(app):
    uid = _ledgerly(app)
    reworded = POSTING.replace("Own the roadmap for our payouts API platform.", "Own the payouts roadmap.")
    app.tracker.update_job(uid, description=reworded)  # the employer edited the posting after it was scored

    shown = gmj_in_process("show", uid[:8]).output

    assert "Ledgerly builds payout APIs for online merchants." in shown  # still in the posting: still shown
    assert "Own the roadmap for our payouts API platform" not in shown
    domain = next(s for s in fit_of(app.tracker.job(uid))["strengths"] if s["component"] == "technical_domain")
    assert [p["quote"] for p in domain["evidence"]] == ["Ledgerly builds payout APIs for online merchants.",
                                                        "Experience with Kafka or other event-driven systems."]
