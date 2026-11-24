"""The tailoring decision (use the CV as it is, light optimisation, custom CV, or the Candidate's review) follows the
same ATS match the Candidate sees, and a Tailored CV is matched again so the explanation shows before → after. The AI
is faked with fixed requirement and rating payloads."""
import json
from pathlib import Path

import docx
import pytest

from give_me_jobs import reports
from give_me_jobs.ats_match import ats_of
from give_me_jobs.config import load_settings
from give_me_jobs.cv.parse import parse
from give_me_jobs.pipeline import App
from helpers import gmj_in_process
from test_ats_match import ACME_RATINGS, ACME_REQUIREMENTS, FakeAI, _met, _ratings


def _job(app, company):
    return next(r for r in app.tracker.jobs(where="company=?", params=(company,)))


def _evaluated(app, company, requirements, ratings) -> str:
    """Evaluate one Job with the fake AI; its uid."""
    uid = _job(app, company)["uid"]
    app.llm = FakeAI(requirements, ratings)
    app.evaluate([uid], force=True)
    return uid


def test_a_job_with_a_high_ats_match_and_a_clean_read_is_used_as_is(app, sample_jobs):
    app.ingest(sample_jobs)
    uid = _evaluated(app, "Acme AI", ACME_REQUIREMENTS, _met(4, 2))  # 10 of 11 points; the CV names every Must-have

    prepared = app.prepare(uid, check_live=False)

    assert prepared["cv"] == str(app.s.path("master_cv"))  # no needless tailoring
    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["decision"], tailoring["before"], tailoring["after"]) == ("READY", 91, None)


FIVE_POINTS = [ACME_REQUIREMENTS[0], ACME_REQUIREMENTS[1], ACME_REQUIREMENTS[4]]  # B2B, AI Agents; Payments


@pytest.mark.parametrize("requirements, ratings, percent, decision", [
    (ACME_REQUIREMENTS, _met(4, 1), 82, "READY"),
    (FIVE_POINTS, _ratings(("B2B", "met", "arp_spm_4"), ("AI Agents", "met", "arp_spm_1"), ("Payments", "not_met")),
     80, "READY"),
    (ACME_REQUIREMENTS, _ratings(("B2B", "met", "arp_spm_4"), ("AI Agents", "met", "arp_spm_1"),  # 8.5 of 11
                                 ("Event-driven Architecture", "met", "arp_spm_5"), ("Cloud", "partly_met", "arp_pm_1"),
                                 ("Payments", "met", "arp_spm_4"), ("Startup", "partly_met", "arp_spm_3")),
     77, "LIGHT_OPTIMIZATION"),
    (FIVE_POINTS, _ratings(("B2B", "met", "arp_spm_4"), ("AI Agents", "partly_met", "arp_spm_1"),
                           ("Payments", "not_met")), 60, "LIGHT_OPTIMIZATION"),
    (ACME_REQUIREMENTS, _ratings(("B2B", "met", "arp_spm_4"), ("AI Agents", "met", "arp_spm_1"),  # 6.5 of 11
                                 ("Event-driven Architecture", "met", "arp_spm_5"),
                                 ("Payments", "partly_met", "arp_spm_4")), 59, "CUSTOM_CV"),
    (FIVE_POINTS, _ratings(("B2B", "met", "arp_spm_4"), ("Payments", "partly_met", "arp_spm_4")), 50, "CUSTOM_CV"),
])
def test_the_decision_follows_the_ats_match_percent(app, sample_jobs, requirements, ratings, percent, decision):
    app.ingest(sample_jobs)
    uid = _evaluated(app, "Acme AI", requirements, ratings)

    app.assess_cv(uid)

    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["before"], tailoring["decision"]) == (percent, decision)


DATA_CONTRACTS = {"kind": "must_have", "skill": "Data Contracts",
                  "quote": "Experience defining data contracts between services"}


def _asking_for_data_contracts(sample_jobs):
    """The sample jobs, Acme AI's posting also requiring data contracts: the example candidate's Fact bank proves
    them (a verified equivalent backed by arp_spm_5), but the master CV never says "data contracts"."""
    acme = next(j for j in sample_jobs if j.company == "Acme AI")
    acme.description = acme.description.replace(
        "- Excellent English;", "- Experience defining data contracts between services.\n- Excellent English;")
    return sample_jobs


def test_a_must_have_the_fact_bank_proves_but_the_cv_doesnt_name_gets_a_light_optimisation_that_names_it(
        app, sample_jobs):
    app.ingest(_asking_for_data_contracts(sample_jobs))
    uid = _evaluated(app, "Acme AI", ACME_REQUIREMENTS + [DATA_CONTRACTS],
                     _met(4, 3) + _ratings(("Data Contracts", "met", "arp_spm_5")))

    prepared = app.prepare(uid, check_live=False)

    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["before"], tailoring["decision"], tailoring["surface"]) == \
           (100, "LIGHT_OPTIMIZATION", ["Data Contracts"])
    assert "Data Contracts" in parse(Path(prepared["cv"])).text


def test_a_cv_the_employers_system_may_not_read_gets_a_custom_cv_even_with_a_high_match(workspace, sample_jobs):
    short = docx.Document()  # a CV with too little selectable text to be parsed
    short.add_paragraph("Marina Costa Ventura — Senior Product Manager")
    short.save(workspace / "profile" / "short_cv.docx")
    (workspace / "config" / "settings.local.yaml").write_text("paths:\n  master_cv: profile/short_cv.docx\n",
                                                              encoding="utf-8")
    app = App(load_settings(workspace))
    app.ingest(sample_jobs)
    uid = _evaluated(app, "Acme AI", ACME_REQUIREMENTS, _met(4, 2))

    app.assess_cv(uid)

    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["before"], tailoring["decision"]) == (91, "CUSTOM_CV")
    assert "risks not being read" in tailoring["reasons"][0]


def test_after_tailoring_the_ats_match_is_worked_out_again_on_the_tailored_cv(app, sample_jobs):
    app.ingest(sample_jobs)
    uid = _evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)  # 73%, Tier C: a light optimisation
    app.llm.payload["ratings"] = _ratings(  # how the AI reads the Tailored CV: Cloud is now plainly met
        ("B2B", "met", "arp_spm_4", "arp_pm_1"), ("AI Agents", "met", "arp_spm_1"),
        ("Event-driven Architecture", "met", "arp_spm_5"), ("Cloud", "met", "arp_pm_1"),
        ("Payments", "met", "arp_spm_4"), ("Startup", "not_met"), ("Portuguese", "unknown"))

    prepared = app.prepare(uid, check_live=False)

    ats = ats_of(app.tracker.job(uid))
    tailoring = ats["tailoring"]
    assert (ats["percent"], ats["tier"]) == (73, "C")  # the master CV's match stays what it was
    assert (tailoring["decision"], tailoring["before"], tailoring["after"]) == ("LIGHT_OPTIMIZATION", 73, 82)
    tailored = tailoring["tailored"]
    assert (tailored["percent"], tailored["up_to"], tailored["tier"]) == (82, 91, "B")
    assert next(r for r in tailored["requirements"] if r["skill"] == "Cloud")["rating"] == "met"
    assert tailoring["cv"] == Path(prepared["cv"]).name


def test_the_tailored_cvs_match_credits_only_the_bullets_that_cv_still_holds(app, sample_jobs):
    app.ingest(sample_jobs)
    three_musts = _ratings(("B2B", "met", "arp_spm_4"), ("AI Agents", "met", "arp_spm_1"),
                           ("Event-driven Architecture", "met", "arp_spm_5"))  # 6 of 11 points: a custom CV
    uid = _evaluated(app, "Acme AI", ACME_REQUIREMENTS, three_musts)
    bullet = {b.id: b.text for b in app.profile.bullets}
    app.llm.payload["roles"] = {"arp_spm": [  # the custom CV keeps two of the senior role's bullets, not arp_spm_5
        {"source_id": "arp_spm_1", "text": bullet["arp_spm_1"]}, {"source_id": "arp_spm_4", "text": bullet["arp_spm_4"]}]}

    app.prepare(uid, check_live=False)

    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["decision"], tailoring["before"], tailoring["after"]) == ("CUSTOM_CV", 55, 36)
    eda = next(r for r in tailoring["tailored"]["requirements"] if r["skill"] == "Event-driven Architecture")
    assert (eda["rating"], eda["evidence"]) == ("unknown", [])


def test_without_an_ai_the_rough_estimate_decides_and_the_tailored_cv_gets_a_rough_estimate_too(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()  # no AI: 85%, and the master CV never says "technical product management"
    uid = _job(app, "Acme AI")["uid"]

    prepared = app.prepare(uid, check_live=False)

    ats = ats_of(app.tracker.job(uid))
    tailoring = ats["tailoring"]
    assert (ats["method"], tailoring["decision"], tailoring["surface"]) == \
           ("rough", "LIGHT_OPTIMIZATION", ["Technical Product Management"])
    # the Tailored CV names every term the Fact bank was credited with, so the rough estimate holds
    assert (tailoring["before"], tailoring["after"], tailoring["tailored"]["tier"]) == (85, 85, None)
    assert "Technical Product Management" in parse(Path(prepared["cv"])).text


DECISION_CODES = ["READY", "LIGHT_OPTIMIZATION", "CUSTOM_CV", "MANUAL_REVIEW"]


def _tailored_acme(app, sample_jobs) -> str:
    """Acme AI evaluated at 73% (Tier C), then lightly optimised into a Tailored CV the AI reads at 82% (Tier B)."""
    app.ingest(sample_jobs)
    uid = _evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)
    app.llm.payload["ratings"] = _ratings(
        ("B2B", "met", "arp_spm_4", "arp_pm_1"), ("AI Agents", "met", "arp_spm_1"),
        ("Event-driven Architecture", "met", "arp_spm_5"), ("Cloud", "met", "arp_pm_1"),
        ("Payments", "met", "arp_spm_4"), ("Startup", "not_met"), ("Portuguese", "unknown"))
    app.prepare(uid, check_live=False)
    return uid


def test_show_names_the_decision_in_plain_words_and_the_match_before_and_after_tailoring(app, sample_jobs):
    uid = _tailored_acme(app, sample_jobs)

    shown = gmj_in_process("show", uid[:8])

    assert shown.exit_code == 0, shown.output
    lines = shown.output.splitlines()
    ats = lines.index("ATS match: 73%, up to 82% if the unknowns are met · Tier C · Estimate (±10)")
    assert lines[ats + 1:ats + 3] == ["  Before → after tailoring: 73% → 82% · Tier C → B",
                                      "    On the Tailored CV: Cloud partly met → met"]
    assert any(line.startswith("CV: Light optimisation — ATS match 73% is under 80%: your most relevant bullets and "
                               "skills go first.") for line in lines)
    assert not [code for code in DECISION_CODES if code in shown.output]


def test_cv_check_names_the_decision_in_plain_words_and_the_ats_match_it_follows(app, sample_jobs):
    app.ingest(sample_jobs)
    uid = _evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

    checked = gmj_in_process("cv", "check", uid[:8])

    assert checked.exit_code == 0, checked.output
    lines = checked.output.splitlines()
    assert lines[:2] == ["Decision: Light optimisation",
                         "  ATS match 73% is under 80%: your most relevant bullets and skills go first."]
    assert "2) ATS match: 73%, up to 82% if the unknowns are met · Tier C · Estimate (±10)" in lines
    assert not [code for code in DECISION_CODES if code in checked.output]
    assert ats_of(app.tracker.job(uid))["tailoring"]["decision"] == "LIGHT_OPTIMIZATION"  # stored for the Job


def test_the_reports_give_the_match_before_and_after_tailoring_and_the_decision_in_plain_words(app, sample_jobs):
    uid = _tailored_acme(app, sample_jobs)
    acme = app.tracker.job(uid)
    app.tracker.record_application(uid, submission_status="Submitted", current_status="Applied",
                                   application_date=acme["discovered_at"], cv_version=Path(acme["cv_version"]).name)

    daily = reports.daily(app).read_text(encoding="utf-8")
    weekly = reports.weekly(app).read_text(encoding="utf-8")

    assert ("    - ATS match: 73%, up to 82% if the unknowns are met · Tier C · Estimate (±10) · "
            "before → after tailoring: 73% → 82%") in daily.splitlines()
    assert f"  - Acme AI: {Path(acme['cv_version']).name} (Light optimisation)" in daily.splitlines()
    assert "Light optimisation/Applied: 1" in weekly
    assert not [code for code in DECISION_CODES if code in daily + weekly]


def test_cv_tailor_says_what_it_decided_in_plain_words(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()  # no AI: Acme AI's rough estimate leads to a light optimisation

    tailored = gmj_in_process("cv", "tailor", _job(app, "Acme AI")["uid"][:8])

    assert tailored.exit_code == 0, tailored.output
    assert json.loads(tailored.output)["decision"] == "Light optimisation"
    assert not [code for code in DECISION_CODES if code in tailored.output]
