"""ATS models as data: when a Job's applicant tracking system is known, its model (config/ats_models.yaml, citing the
ATS candidate-matching research note) labels the ATS match in that system's own vocabulary and brings its file limits,
tips and verification status. Unknown and unmodelled systems use the general model. The AI is faked."""
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from give_me_jobs import reports
from give_me_jobs.ats_match import ats_of
from give_me_jobs.config import load_settings
from give_me_jobs.pipeline import App
from helpers import gmj_in_process
from test_ats_match import ACME_REQUIREMENTS, FakeAI, _estimate, _job, _met, _report_entry

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("ratings, tier, label", [
    (_met(4, 2), "A", "Strong"), (_met(4, 1), "B", "Good"), (_met(3, 3), "C", "Partial"), (_met(2, 3), "D", "Limited"),
])
def test_a_greenhouse_job_carries_the_label_greenhouse_would_likely_show(app, sample_jobs, ratings, tier, label):
    app.ingest(sample_jobs)  # Acme AI's posting is on Greenhouse

    ats = _estimate(app, "Acme AI", ACME_REQUIREMENTS, ratings)

    system = ats["system"]
    assert (ats["tier"], system["name"], system["model"], system["native_label"]) == (tier, "Greenhouse", "greenhouse",
                                                                                      label)


def test_a_rough_estimate_is_not_put_in_the_systems_own_words_but_still_gets_its_tips_and_file_limits(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()  # no AI

    ats = ats_of(_job(app, "Acme AI"))
    shown = gmj_in_process("show", _job(app, "Acme AI")["uid"][:8]).output

    assert (ats["method"], ats["system"]["name"], ats["system"]["native_label"]) == ("rough", "Greenhouse", None)
    assert ats["system"]["tips"] and ats["checks"]["readability"]["limits"]["source"] == "Greenhouse"
    assert "  Employer's system: Greenhouse (Talent Matching) — without the AI, this estimate isn't put in Greenhouse's " \
           "own terms." in shown.splitlines()


GREENHOUSE_LIMITS = {"formats": ["doc", "docx", "pdf", "rtf", "txt"], "max_mb": 2.5, "source": "Greenhouse"}


def test_a_greenhouse_job_reads_the_cv_against_greenhouses_file_limits_and_carries_its_tips(app, sample_jobs):
    app.ingest(sample_jobs)

    ats = _estimate(app, "Acme AI", ACME_REQUIREMENTS, _met(4, 1))

    readability = ats["checks"]["readability"]
    assert readability["limits"] == ats["system"]["file_limits"] == GREENHOUSE_LIMITS
    assert next(i["detail"] for i in readability["items"] if i["name"] == "file_format") == \
           "PDF (accepted: DOC, DOCX, PDF, RTF, TXT)"
    tips = ats["system"]["tips"]
    assert "Name each Must-have you meet in the CV itself; Talent Matching reads your CV, not your form answers." in tips
    assert "Keep the file under 2.5 MB; Greenhouse can't parse larger CVs." in tips
    assert ats["system"]["form_answers"] is False


def _on(app, sample_jobs, system: str, ratings=_met(4, 1)) -> dict:
    """Acme AI's posting, tracked as another employer's on `system` and evaluated with the fake AI: its ATS match."""
    acme = next(j for j in sample_jobs if j.company == "Acme AI")
    company = f"Acme on {system or 'an unknown system'}"
    app.ingest([replace(acme, external_id=f"acme-{system}", company=company, ats=system)])
    return _estimate(app, company, ACME_REQUIREMENTS, ratings)


GENERAL_LIMITS = {"formats": ["pdf", "docx"], "max_mb": 2.5, "source": "general rules"}
GENERAL_TIP = "Cover each Must-have you truthfully meet, in your field's standard terms."


@pytest.mark.parametrize("detected, label", [("greenhouse", "Needs manual review"), ("workday", "ungraded"),
                                             ("ashby", "skipped (left to the reviewer)")])
def test_a_cv_the_system_may_not_read_would_likely_go_unscored_in_its_own_words(workspace, sample_jobs, detected,
                                                                                label):
    pdf = (workspace / "profile" / "master_cv.pdf").read_bytes()
    (workspace / "profile" / "big_cv.pdf").write_bytes(pdf + b"\n%" + b"0" * (3 * 1024 * 1024) + b"\n")
    (workspace / "config" / "settings.local.yaml").write_text("paths:\n  master_cv: profile/big_cv.pdf\n",
                                                              encoding="utf-8")
    app = App(load_settings(workspace))

    ats = _on(app, sample_jobs, detected, _met(4, 2))  # Tier A, but over the size limit that applies on each

    assert (ats["tier"], ats["checks"]["readability"]["status"]) == ("A", "high")
    assert ats["system"]["native_label"] == label


def test_an_icims_job_uses_the_general_model_with_the_note_that_icims_ranks_against_other_applicants(app, sample_jobs):
    ats = _on(app, sample_jobs, "icims")

    system = ats["system"]
    assert (system["name"], system["model"], system["native_label"]) == ("iCIMS", "general", None)
    assert "ranks you against the other applicants for the same job" in system["note"]
    assert ats["checks"]["readability"]["limits"] == system["file_limits"] == GENERAL_LIMITS
    assert GENERAL_TIP in system["tips"]
    assert system["verification"] == "general_rules"
    assert ats["percent"] == 82  # the estimate itself is the same on every system: 9 of 11 points


@pytest.mark.parametrize("detected, key", [("", "unknown"), ("unknown", "unknown"), ("bamboohr", "bamboohr")])
def test_a_job_on_an_unknown_or_unmodelled_system_uses_the_general_model(app, sample_jobs, detected, key):
    ats = _on(app, sample_jobs, detected)

    system = ats["system"]
    assert (system["key"], system["name"], system["model"], system["native_label"]) == (key, None, "general", None)
    assert ats["checks"]["readability"]["limits"] == system["file_limits"] == GENERAL_LIMITS
    assert GENERAL_TIP in system["tips"] and system["verification"] == "general_rules"
    assert system["note"] is None


RESEARCH = ROOT / "docs" / "research" / "ats-candidate-matching.md"


def _sections() -> set[str]:
    return {line[3:].strip() for line in RESEARCH.read_text(encoding="utf-8").splitlines() if line.startswith("## ")}


@pytest.mark.parametrize("detected, name, label, verification", [  # Tier B, 82%
    ("greenhouse", "Greenhouse", "Good", "verified"),
    ("lever", "Lever", "a Talent Fit of about 82%", "partly_unverified"),  # its help center: search snippets only
    ("ashby", "Ashby", "about 82% of criteria met, in its optional percentage column", "partly_unverified"),
    ("workable", "Workable", "a score of about 82 out of 100", "verified"),
    ("workday", "Workday", "grade B", "partly_unverified"),
    ("smartrecruiters", "SmartRecruiters", "3 stars (High)", "partly_unverified"),
    ("icims", "iCIMS", None, "general_rules"),
    ("gupy", "Gupy", None, "partly_unverified"),  # a ranked list with no number or label
])
def test_each_systems_model_gives_its_label_its_verification_status_and_the_research_it_comes_from(
        app, sample_jobs, detected, name, label, verification):
    system = _on(app, sample_jobs, detected)["system"]

    assert (system["name"], system["native_label"], system["verification"]) == (name, label, verification)
    assert system["citations"] and all(c.startswith("docs/research/ats-candidate-matching.md § ")
                                       for c in system["citations"])
    assert {c.split(" § ", 1)[1] for c in system["citations"]} <= _sections()
    assert bool(system["unverified"]) == (verification != "verified")  # what the research couldn't verify, named


def test_what_the_research_saw_only_in_search_snippets_is_marked_unverified(app, sample_jobs):
    lever = _on(app, sample_jobs, "lever")

    assert "the file formats and the 10 MB limit (snippet only)" in lever["system"]["unverified"]
    assert lever["checks"]["readability"]["limits"] == {"formats": ["docx", "pdf", "rtf", "html", "odt"], "max_mb": 10,
                                                        "source": "Lever (unverified)"}


def test_changing_a_models_data_changes_its_label_tips_file_limits_and_the_tailoring_decision(workspace, sample_jobs):
    path = workspace / "config" / "ats_models.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["models"]["greenhouse"].update(native_labels=[{"tiers": ["A", "B"], "label": "Bom ({percent}%)"}],
                                        file_limits={"formats": ["pdf"], "max_mb": 0.05, "verified": True},
                                        tips=["A tip kept in the data file."])
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    app = App(load_settings(workspace))
    app.ingest(sample_jobs)
    _estimate(app, "Acme AI", ACME_REQUIREMENTS, _met(4, 2))  # 91%, Tier A: used as is, if the CV reads cleanly
    uid = _job(app, "Acme AI")["uid"]

    app.assess_cv(uid)

    ats = ats_of(app.tracker.job(uid))
    assert (ats["system"]["native_label"], ats["system"]["tips"]) == ("Bom (91%)", ["A tip kept in the data file."])
    readability = ats["checks"]["readability"]
    assert readability["limits"] == {"formats": ["pdf"], "max_mb": 0.05, "source": "Greenhouse"}
    assert readability["status"] == "high"  # the 0.1 MB master CV is over this limit
    assert ats["tailoring"]["decision"] == "CUSTOM_CV" and "(limit: 0.05 MB)" in ats["tailoring"]["reasons"][0]


INTERNAL_CODES = ["partly_unverified", "general_rules", "form_answers", "native_label", "estimate_with", "smartrecruiters"]


def _system_section(shown: str) -> list[str]:
    """The employer's-system lines of `gmj show`: its headline and the lines indented under it."""
    lines = shown.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("  Employer's system: "))
    end = next(i for i in range(start + 1, len(lines)) if not lines[i].startswith("    "))
    return lines[start:end]


def test_show_puts_the_estimate_in_greenhouses_words_with_what_it_reads_its_tips_and_its_sources(app, sample_jobs):
    app.ingest(sample_jobs)
    _estimate(app, "Acme AI", ACME_REQUIREMENTS, _met(4, 1))

    shown = gmj_in_process("show", _job(app, "Acme AI")["uid"][:8])

    assert shown.exit_code == 0, shown.output
    section = _system_section(shown.output)
    assert section[0] == "  Employer's system: Greenhouse (Talent Matching) — on Greenhouse this would likely show as Good."
    assert section[1].startswith("    Only if the employer turns it on: Talent Matching is part of the Real Talent "
                                 "add-on")
    assert section[2].startswith("    What it reads: your CV only") and \
           section[2].endswith("; your form answers don't count towards it.")
    assert "      · Keep the file under 2.5 MB; Greenhouse can't parse larger CVs." in section
    assert "    Verified from Greenhouse's own documentation (source: docs/research/ats-candidate-matching.md § " \
           "Greenhouse)." in section
    assert "    The label is gmj's reading of this estimate in Greenhouse's terms, not Greenhouse's own score." in section
    assert "CV readability: low risk of not being scored (master_cv.pdf; Greenhouse: DOC, DOCX, PDF, RTF or TXT up " \
           "to 2.5 MB)" in shown.output
    assert not [code for code in INTERNAL_CODES if code in shown.output]


def test_show_says_when_general_rules_apply_and_what_couldnt_be_verified(app, sample_jobs):
    icims = _on(app, sample_jobs, "icims")
    unknown = _on(app, sample_jobs, "")

    on_icims = _system_section(gmj_in_process("show", _job(app, "Acme on icims")["uid"][:8]).output)
    elsewhere = _system_section(gmj_in_process("show", _job(app, "Acme on an unknown system")["uid"][:8]).output)

    assert on_icims[0] == "  Employer's system: iCIMS (Candidate Ranking using Role Fit) — general rules apply."
    assert on_icims[1] == f"    {icims['system']['note']}"
    assert any(line.startswith("    General rules, not iCIMS's own (source: docs/research/ats-candidate-matching.md § "
                               "iCIMS; ") for line in on_icims)
    assert "    Unverified about iCIMS: the tier mechanics and the add-on status (snippet only); its audit figures " \
           "and knockout questions; its CV parsing and file limits (docs behind a login)." in on_icims
    assert elsewhere[0] == "  Employer's system: not known — general rules apply."
    assert unknown["system"]["citations"] == [
        "docs/research/ats-candidate-matching.md § Implications for an ATS match % estimate"]
    assert any(line.startswith("    General rules, not specific to this employer's system (source: ") for line in elsewhere)


def test_rescoring_after_a_fact_bank_change_keeps_the_employers_system(workspace, app, sample_jobs):
    from test_scores_stay_up_to_date import GENERATIVE, _edit_fact_bank
    app.ingest(sample_jobs)
    _estimate(app, "Acme AI", ACME_REQUIREMENTS, _met(4, 1))  # Tier B

    app = _edit_fact_bank(workspace, *GENERATIVE)
    app.llm = FakeAI(ACME_REQUIREMENTS, _met(4, 2))  # the AI now rates one more Nice-to-have met: Tier A
    done = app.rescore()

    acme = _job(app, "Acme AI")
    assert done["rescored"] == [acme["uid"]]
    system = ats_of(acme)["system"]
    assert (system["name"], system["native_label"], system["file_limits"]) == ("Greenhouse", "Strong", GREENHOUSE_LIMITS)


def test_rescoring_after_an_answers_change_refreshes_the_employers_system_with_the_checks(workspace, app, sample_jobs):
    app.ingest(sample_jobs)
    _estimate(app, "Acme AI", ACME_REQUIREMENTS, _met(4, 1))  # Tier B: Good
    acme = _job(app, "Acme AI")
    stored = ats_of(acme)
    del stored["system"]  # as stored before the employer's system was recorded
    app.tracker.update_job(acme["uid"], ats_explanation=stored)
    app.tracker.commit()
    pdf = (workspace / "profile" / "master_cv.pdf").read_bytes()  # a new master CV, over Greenhouse's 2.5 MB
    (workspace / "profile" / "big_cv.pdf").write_bytes(pdf + b"\n%" + b"0" * (3 * 1024 * 1024) + b"\n")
    (workspace / "config" / "settings.local.yaml").write_text("paths:\n  master_cv: profile/big_cv.pdf\n",
                                                              encoding="utf-8")
    answers = workspace / "profile" / "application_answers.yaml"
    data = yaml.safe_load(answers.read_text(encoding="utf-8"))
    data["work_eligibility"]["authorized_to_work_in_brazil"] = True
    answers.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    app = App(load_settings(workspace))

    done = app.rescore()

    assert done["rechecked"] == [acme["uid"]]  # only the checks are worked out again, with the system's block
    ats = ats_of(_job(app, "Acme AI"))
    assert (ats["percent"], ats["tier"], ats["checks"]["readability"]["status"]) == (82, "B", "high")
    assert (ats["system"]["name"], ats["system"]["native_label"]) == ("Greenhouse", "Needs manual review")
    assert ats["checks"]["readability"]["limits"] == GREENHOUSE_LIMITS


def test_cv_check_reads_the_cv_against_the_employers_system_and_names_it(app, sample_jobs):
    app.ingest(sample_jobs)
    _estimate(app, "Acme AI", ACME_REQUIREMENTS, _met(4, 1))

    checked = gmj_in_process("cv", "check", _job(app, "Acme AI")["uid"][:8])

    assert checked.exit_code == 0, checked.output
    lines = checked.output.splitlines()
    assert "1) CV readability: low risk of not being scored (master_cv.pdf; Greenhouse: DOC, DOCX, PDF, RTF or TXT up " \
           "to 2.5 MB)" in lines
    assert "   Employer's system: Greenhouse (Talent Matching) — on Greenhouse this would likely show as Good." in lines
    assert "PDF/DOCX accepted" not in checked.output  # the old notes, kept in code and not from the research


def test_the_daily_report_gives_each_best_job_its_employers_system_and_how_far_it_is_verified(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()  # no AI: rough estimates
    _estimate(app, "Acme AI", ACME_REQUIREMENTS, _met(4, 1))
    _estimate(app, "PayLatam", [{"kind": "must_have", "skill": "SQL", "quote": "Comfortable with SQL"}],
              [{"skill": "SQL", "rating": "partly_met", "bullet_ids": ["arp_pm_1"]}])  # on Lever

    report = reports.daily(app).read_text(encoding="utf-8")

    assert "    - Employer's system: Greenhouse (Talent Matching) — on Greenhouse this would likely show as Good." in \
           _report_entry(report, "Acme AI")
    assert "    - Employer's system: Lever (Talent Fit) — on Lever this would likely show as a Talent Fit of about " \
           "50%. Partly unverified." in _report_entry(report, "PayLatam")
    assert "    - Employer's system: not known — general rules apply." in _report_entry(report, "BuildFast")

