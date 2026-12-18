"""The tailoring decision (use the CV as it is, light optimisation, custom CV, or the Candidate's review) follows the
same ATS match the Candidate sees, and a Tailored CV is matched again so the explanation shows before → after. The AI
is faked with fixed requirement and rating payloads."""
import json
from pathlib import Path

import docx
import pytest

from give_me_jobs import reports
from give_me_jobs.ats_match import ats_of
from give_me_jobs.cv.parse import parse
from helpers import (ACME_RATINGS, ACME_REQUIREMENTS, ats_ai, cv_at, evaluated, gmj_in_process, job_of, met,
                     ratings)


def test_a_job_with_a_high_ats_match_and_a_clean_read_is_used_as_is(app, sample_jobs):
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, met(4, 2))  # 10 of 11 points; the CV names every Must-have

    prepared = app.prepare(uid, check_live=False)

    assert prepared["cv"] == str(app.s.path("master_cv"))  # no needless tailoring
    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["decision"], tailoring["before"], tailoring["after"]) == ("READY", 91, None)


FIVE_POINTS = [ACME_REQUIREMENTS[0], ACME_REQUIREMENTS[1], ACME_REQUIREMENTS[4]]  # B2B, AI Agents; Payments


@pytest.mark.parametrize("requirements, rated, percent, decision", [
    (ACME_REQUIREMENTS, met(4, 1), 82, "READY"),
    (FIVE_POINTS, ratings(("B2B", "met", "arp_spm_4"), ("AI Agents", "met", "arp_spm_1"), ("Payments", "not_met")),
     80, "READY"),
    (ACME_REQUIREMENTS, ratings(("B2B", "met", "arp_spm_4"), ("AI Agents", "met", "arp_spm_1"),  # 8.5 of 11
                                 ("Event-driven Architecture", "met", "arp_spm_5"), ("Cloud", "partly_met", "arp_pm_1"),
                                 ("Payments", "met", "arp_spm_4"), ("Startup", "partly_met", "arp_spm_3")),
     77, "LIGHT_OPTIMIZATION"),
    (FIVE_POINTS, ratings(("B2B", "met", "arp_spm_4"), ("AI Agents", "partly_met", "arp_spm_1"),
                           ("Payments", "not_met")), 60, "LIGHT_OPTIMIZATION"),
    (ACME_REQUIREMENTS, ratings(("B2B", "met", "arp_spm_4"), ("AI Agents", "met", "arp_spm_1"),  # 6.5 of 11
                                 ("Event-driven Architecture", "met", "arp_spm_5"),
                                 ("Payments", "partly_met", "arp_spm_4")), 59, "CUSTOM_CV"),
    (FIVE_POINTS, ratings(("B2B", "met", "arp_spm_4"), ("Payments", "partly_met", "arp_spm_4")), 50, "CUSTOM_CV"),
])
def test_the_decision_follows_the_ats_match_percent(app, sample_jobs, requirements, rated, percent, decision):
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", requirements, rated)

    app.assess_cv(uid)

    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["before"], tailoring["decision"]) == (percent, decision)


STARTUP_REQUIRED = [*ACME_REQUIREMENTS[:4], {"kind": "must_have", "skill": "Startup",
                                             "quote": "Startup experience (Series B)."}, *ACME_REQUIREMENTS[4:5]]


def test_a_must_have_the_fact_bank_cant_prove_needs_your_review_even_with_a_high_match(app, sample_jobs):
    app.ingest(sample_jobs)
    # every Must-have met but startup experience, which no Fact bank entry proves: 9 of 11 points
    uid = evaluated(app, "Acme AI", STARTUP_REQUIRED, met(4, 1) + ratings(("Startup", "not_met")))

    app.assess_cv(uid)

    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["before"], tailoring["decision"]) == (82, "MANUAL_REVIEW")
    assert tailoring["reasons"][0] == ('A Must-have your Fact bank can\'t prove: Startup ("Startup experience (Series '
                                       'B)."). Decide whether to apply anyway.')


def test_a_match_stored_before_the_fact_banks_proof_was_kept_names_no_must_have_as_unprovable(app, sample_jobs):
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", STARTUP_REQUIRED, met(4, 1) + ratings(("Startup", "not_met")))
    stored = ats_of(app.tracker.job(uid))
    for r in stored["requirements"]:  # as a tracker from before this change holds it, until it is rescored
        del r["proof"], r["surface"]
    app.tracker.update_job(uid, ats_explanation=stored)
    app.tracker.commit()

    app.assess_cv(uid)

    assert ats_of(app.tracker.job(uid))["tailoring"]["decision"] == "READY"


def test_a_failed_knockout_needs_your_review(app, sample_jobs):
    acme = next(j for j in sample_jobs if j.company == "Acme AI")
    acme.description += "\n- Fluent Spanish is required."  # the example candidate answered Intermediate
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, met(4, 2))

    app.assess_cv(uid)

    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["before"], tailoring["decision"]) == (91, "MANUAL_REVIEW")
    assert tailoring["reasons"][0].startswith("A knockout requirement your Application answers don't meet: Language "
                                              '("Fluent Spanish is required.")')


def test_only_the_ats_match_and_its_checks_decide_not_the_fit_scores_unmet_must_haves(app, sample_jobs):
    app.ingest(sample_jobs)
    uid = job_of(app, "Acme AI")["uid"]
    app.llm = ats_ai(ACME_REQUIREMENTS, met(4, 2))
    app.llm.payload["unmet_mandatory"] = ["hands-on MLOps experience"]  # what the Fit score's AI believes is missing
    app.evaluate([uid], force=True)

    app.assess_cv(uid)

    assert ats_of(app.tracker.job(uid))["tailoring"]["decision"] == "READY"


def test_a_required_language_your_answers_dont_settle_is_a_knockout_to_answer_not_a_review(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()  # no AI; DataGmbH: "Fluent German required."; the example candidate gave no German level
    data_gmbh = job_of(app, "DataGmbH")

    app.assess_cv(data_gmbh["uid"])

    ats = ats_of(app.tracker.job(data_gmbh["uid"]))
    assert ats["checks"]["knockout"]["status"] == "unknown"
    assert ats["tailoring"]["decision"] != "MANUAL_REVIEW"


DATA_CONTRACTS ={"kind": "must_have", "skill": "Data Contracts",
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
    # reading the master CV, the AI can't tell whether it shows data contracts
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS + [DATA_CONTRACTS],
                    met(4, 3) + ratings(("Data Contracts", "unknown")))
    app.llm.payload["ratings"] = met(4, 3) + ratings(("Data Contracts", "met", "arp_spm_5"))  # the Tailored CV names them

    prepared = app.prepare(uid, check_live=False)

    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    # 11 of 13 points on the master CV: high, but a Must-have could be surfaced, so the CV isn't used as it is
    assert (tailoring["before"], tailoring["decision"], tailoring["surface"]) == \
           (85, "LIGHT_OPTIMIZATION", ["Data Contracts"])
    assert "Data Contracts" in parse(Path(prepared["cv"])).text
    assert tailoring["after"] == 100


def test_a_cv_the_employers_system_may_not_read_gets_a_custom_cv_and_shows_it_nothing_to_match(workspace, sample_jobs):
    short = docx.Document()  # a CV with too little selectable text to be parsed
    short.add_paragraph("Marina Costa Ventura — Senior Product Manager")
    short.save(workspace / "profile" / "short_cv.docx")
    app = cv_at(workspace, "short_cv.docx")
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, met(4, 2))  # the AI cites bullets this CV doesn't hold

    app.assess_cv(uid)

    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["before"], tailoring["decision"]) == (0, "CUSTOM_CV")
    assert "risks not being read" in tailoring["reasons"][0]


def test_after_tailoring_the_ats_match_is_worked_out_again_on_the_tailored_cv(app, sample_jobs):
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)  # 73%, Tier C: a light optimisation
    app.llm.payload["ratings"] = ratings(  # how the AI reads the Tailored CV: Cloud is now plainly met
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


def test_the_tailored_cvs_match_credits_citations_the_ai_wraps_in_brackets(app, sample_jobs):
    """#5: the "after" value is rated the same way as the master CV's match, so a bracketed citation counts there too."""
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)
    app.llm.payload["ratings"] = ratings(
        ("B2B", "met", "[arp_spm_4]", "[arp_pm_1]"), ("AI Agents", "met", "[arp_spm_1]"),
        ("Event-driven Architecture", "met", "[arp_spm_5]"), ("Cloud", "met", "[arp_pm_1]"),
        ("Payments", "met", "[arp_spm_4]"), ("Startup", "not_met"), ("Portuguese", "unknown"))

    app.prepare(uid, check_live=False)

    assert ats_of(app.tracker.job(uid))["tailoring"]["after"] == 82  # as with bare citations, above


def test_redoing_a_match_stored_before_the_fix_rates_the_tailored_cv_again_too(app, sample_jobs):
    """#5: a Job with a Tailored CV is redone with one rating call per CV (the master CV, then the Tailored CV for
    the "after" value), and no requirement extraction."""
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)
    app.prepare(uid, check_live=False)
    ats = ats_of(app.tracker.job(uid))
    ats["inputs"].pop("ats_reading")  # as stored before #5
    ats["tailoring"]["after"] = 0  # the spoiled "after"
    app.tracker.update_job(uid, ats_explanation=ats)

    app.llm = ats_ai(ACME_REQUIREMENTS, ACME_RATINGS)
    done = app.rescore()

    assert done["ats_match_redone"] == [uid]
    assert app.llm.asked == {"extract": 0, "rate": 2, "other": 0}
    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["before"], tailoring["after"]) == (73, 73)  # rated as the master CV is, by this fake AI


def _master_cv_without_cloud(workspace):
    """The agent, with a master CV (DOCX) made from the example candidate's Fact bank but leaving out the Google Cloud
    certification and skill: the only places the Fact bank names cloud."""
    from give_me_jobs.cv.render import render_cv
    from give_me_jobs.cv.tailor import base_cv
    app = cv_at(workspace, "master_cv.docx")
    cv = base_cv(app.profile)
    cv["certifications"] = [c for c in cv["certifications"] if "Cloud" not in c["name"]]
    cv["skills"] = {group: [s for s in skills if "Cloud" not in s] for group, skills in cv["skills"].items()}
    render_cv(cv, workspace / "profile" / "master_cv.docx")
    return app


CLOUD_BY_CERTIFICATE = ratings(  # Cloud is met by the Google Cloud certification
    ("B2B", "met", "arp_spm_4", "arp_pm_1"), ("AI Agents", "met", "arp_spm_1"),
    ("Event-driven Architecture", "met", "arp_spm_5"), ("Cloud", "met", "certification:Google Cloud Digital Leader"),
    ("Payments", "met", "arp_spm_4"), ("Startup", "not_met"), ("Portuguese", "unknown"))


def test_before_tailoring_the_match_reads_the_master_cv_and_what_only_the_fact_bank_proves_could_be_surfaced(
        workspace, sample_jobs):
    app = _master_cv_without_cloud(workspace)
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, CLOUD_BY_CERTIFICATE)

    prepared = app.prepare(uid, check_live=False)

    ats = ats_of(app.tracker.job(uid))
    cloud = next(r for r in ats["requirements"] if r["skill"] == "Cloud")
    # the master CV doesn't hold the certificate the rating cites, but the Fact bank proves cloud with it
    assert (cloud["rating"], cloud["surface"], cloud["proof"]) == (
        "unknown", True, ["certification:Google Cloud Digital Leader"])
    tailoring = ats["tailoring"]
    assert (tailoring["decision"], tailoring["surface"]) == ("LIGHT_OPTIMIZATION", ["Cloud"])
    # before: 7 of 11 points on the master CV; after: the Tailored CV holds the certificate, so Cloud counts: 9 of 11
    assert (tailoring["before"], tailoring["after"]) == (64, 82)
    assert "Google Cloud Digital Leader" in parse(Path(prepared["cv"])).text


def test_show_says_what_could_be_surfaced_by_tailoring_with_the_fact_bank_entry_that_proves_it(workspace, sample_jobs):
    app = _master_cv_without_cloud(workspace)
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, CLOUD_BY_CERTIFICATE)

    lines = gmj_in_process("show", uid[:8]).output.splitlines()

    cloud = lines.index('    ? Cloud: unknown, could be surfaced by tailoring — "cloud (AWS)"')
    assert lines[cloud + 1] == '        Your Fact bank: "Certification: Google Cloud Digital Leader, Google Cloud"'


def test_the_tailored_cvs_match_credits_only_the_bullets_that_cv_still_holds(app, sample_jobs):
    app.ingest(sample_jobs)
    three_musts = ratings(("B2B", "met", "arp_spm_4"), ("AI Agents", "met", "arp_spm_1"),
                           ("Event-driven Architecture", "met", "arp_spm_5"))  # 6 of 11 points: a custom CV
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, three_musts)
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
    app.evaluate()  # no AI: 79%, and the master CV never says "technical product management"
    uid = job_of(app, "Acme AI")["uid"]

    prepared = app.prepare(uid, check_live=False)

    ats = ats_of(app.tracker.job(uid))
    tailoring = ats["tailoring"]
    assert (ats["method"], tailoring["decision"], tailoring["surface"]) == \
           ("rough", "LIGHT_OPTIMIZATION", ["Technical Product Management"])
    # the Tailored CV names it (2 points more: 33 of 39), as the Fact bank proves it
    assert (tailoring["before"], tailoring["after"], tailoring["tailored"]["tier"]) == (79, 85, None)
    assert "Technical Product Management" in parse(Path(prepared["cv"])).text


DECISION_CODES = ["READY", "LIGHT_OPTIMIZATION", "CUSTOM_CV", "MANUAL_REVIEW"]


def _tailored_acme(app, sample_jobs) -> str:
    """Acme AI evaluated at 73% (Tier C), then lightly optimised into a Tailored CV the AI reads at 82% (Tier B)."""
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)
    app.llm.payload["ratings"] = ratings(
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
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)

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

    tailored = gmj_in_process("cv", "tailor", job_of(app, "Acme AI")["uid"][:8])

    assert tailored.exit_code == 0, tailored.output
    assert (json.loads(tailored.output)["status"], json.loads(tailored.output)["decision"]) == ("Ready", "Light optimisation")
    assert not [code for code in DECISION_CODES if code in tailored.output]
