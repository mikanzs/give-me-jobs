"""Scores stay up to date: each explanation records the inputs it was worked out from (the Fact bank, the
Application answers and the Preferences that shape it), so a Job whose inputs have changed since reads stale, and the
next Run, or `gmj rescore`, works its scores out again. The AI is faked with fixed requirement and rating payloads."""
from pathlib import Path

import yaml

from give_me_jobs.ats_match import ats_of
from give_me_jobs.config import load_settings
from give_me_jobs.explanation import fit_of
from give_me_jobs.pipeline import App
from helpers import (ACME_RATINGS, ACME_REQUIREMENTS, GENERATIVE, PAYMENTS_PM, answering, ats_ai, cv_at, edit_fact_bank,
                     evaluated, gmj_in_process, ipe_job, job_of, jobs_file, met, ratings)


def test_a_job_scored_before_its_fact_bank_bullet_changed_reads_stale(workspace, app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    assert app.stale(job_of(app, "Acme AI")) == []

    app = edit_fact_bank(workspace, *GENERATIVE)

    assert app.stale(job_of(app, "Acme AI")) == ["fact_bank"]


def test_rescoring_works_the_stale_scores_out_again_from_the_changed_fact_bank(workspace, app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()  # no AI: Acme AI's rough estimate is 79%, Generative AI not in the Fact bank
    acme = job_of(app, "Acme AI")
    assert "Generative AI" in [g["term"] for g in fit_of(acme)["gaps"]]

    app = edit_fact_bank(workspace, *GENERATIVE)
    done = app.rescore()

    acme = job_of(app, "Acme AI")
    assert acme["uid"] in done["rescored"]
    ats = ats_of(acme)
    # Generative AI, a term of the posting's requirements, is now proven by the Fact bank, but the master CV still
    # doesn't name it: the match stays at 31 of 39 points, and a Tailored CV could surface it
    assert (ats["percent"], ats["points"], ats["out_of"]) == (79, 31, 39)
    generative = next(r for r in ats["requirements"] if r["skill"] == "Generative AI")
    assert (generative["rating"], generative["surface"], generative["proof"]) == ("not_met", True, ["arp_spm_1"])
    assert "Generative AI" not in [g["term"] for g in fit_of(acme)["gaps"]]
    assert app.stale(acme) == []


def test_the_next_run_rescores_the_jobs_whose_fact_bank_changed(workspace, app, sample_jobs, tmp_path):
    app.ingest(sample_jobs)
    app.evaluate()
    edit_fact_bank(workspace, *GENERATIVE)

    run = gmj_in_process("run-daily", "--from-file", str(jobs_file(tmp_path, 0)))  # Acme AI, already tracked

    assert run.exit_code == 0, run.output
    app = App(load_settings(workspace))
    acme = job_of(app, "Acme AI")
    generative = next(r for r in ats_of(acme)["requirements"] if r["skill"] == "Generative AI")
    assert (generative["surface"], app.stale(acme)) == (True, [])
    report = next((workspace / "data" / "reports").glob("*.md")).read_text(encoding="utf-8")
    scored = len(app.tracker.jobs(stage=["qualified", "review", "low_fit", "prepared", "blocked", "manual"]))
    assert (f"- Scores worked out again, as your Fact bank, master CV, Application answers or Preferences changed: "
            f"**{scored}**") in report.splitlines()


AUTHORIZED = PAYMENTS_PM + "\n- You must be authorized to work in Brazil."
IPE_REQUIREMENTS = [{"kind": "must_have", "skill": "Payments",
                     "quote": "4+ years as a Product Manager in fintech, payments or financial infrastructure."}]
IPE_RATINGS = ratings(("Payments", "met", "arp_spm_4"))


def _ipe(app) -> str:
    """Track and evaluate, with the fake AI, one remote Job hiring in Brazil that requires work authorization; its
    uid."""
    job = ipe_job(AUTHORIZED)
    app.ingest([job])
    app.llm = ats_ai(IPE_REQUIREMENTS, IPE_RATINGS)
    app.evaluate([job.uid])
    return job.uid


def test_a_changed_application_answer_redoes_the_knockout_check_without_asking_the_ai_again(workspace, app):
    uid = _ipe(app)
    assert ats_of(app.tracker.job(uid))["checks"]["knockout"]["status"] == "unknown"
    fit = fit_of(app.tracker.job(uid))

    answering(workspace, "identity", years_pm_experience=8)
    app = answering(workspace, authorized_to_work_in_brazil=True)
    app.llm = ats_ai(IPE_REQUIREMENTS, IPE_RATINGS)
    assert app.stale(app.tracker.job(uid)) == ["answers"]
    done = app.rescore()

    job = app.tracker.job(uid)
    assert done == {"rescored": [], "ats_match_redone": [], "ats_match_waiting": [], "rechecked": [uid]}
    assert ats_of(job)["checks"]["knockout"]["status"] == "pass"
    assert app.llm.asked == {"extract": 0, "rate": 0, "other": 0}  # the Fit score and ATS ratings never read answers
    assert fit_of(job) == fit
    assert app.stale(job) == []


def _prefer(workspace: Path, **scoring) -> App:
    """These scoring Preferences as the Candidate's local override; the agent as the next Run starts it."""
    (workspace / "config" / "settings.local.yaml").write_text(yaml.safe_dump({"scoring": scoring}), encoding="utf-8")
    return App(load_settings(workspace))


def test_changed_fit_weights_in_preferences_rescore_the_fit_score(workspace, app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    assert fit_of(job_of(app, "Acme AI"))["total"] == 91

    # ten points move from the company component (4 of 10 earned) to ownership (full marks): 91 becomes 97
    app = _prefer(workspace, fit={"weights": {"pm_responsibilities": 35, "company_strategy": 0}})
    assert app.stale(job_of(app, "Acme AI")) == ["preferences"]
    app.rescore()

    fit = fit_of(job_of(app, "Acme AI"))
    assert ([c["weight"] for c in fit["components"]], fit["total"]) == ([35, 20, 20, 15, 0, 10], 97)


def test_a_changed_threshold_moves_the_job_to_the_stage_its_score_now_earns(workspace, app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    acme = job_of(app, "Acme AI")
    assert (acme["fit_score"], acme["stage"]) == (91, "qualified")

    app = _prefer(workspace, apply_threshold=95)
    app.rescore()

    acme = job_of(app, "Acme AI")
    assert (acme["stage"], fit_of(acme)["band"]) == ("review", "excellent")


def test_rescoring_rates_the_requirements_again_but_reuses_the_unchanged_postings_requirement_analysis(
        workspace, app, sample_jobs):
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, ACME_RATINGS)
    assert ats_of(app.tracker.job(uid))["percent"] == 73

    app = edit_fact_bank(workspace, *GENERATIVE)
    app.llm = ats_ai(ACME_REQUIREMENTS[:2], met(4, 3))  # what the AI would read in the posting now, if asked
    app.rescore()

    ats = ats_of(app.tracker.job(uid))
    assert [r["skill"] for r in ats["requirements"]] == [r["skill"] for r in ACME_REQUIREMENTS]
    assert (ats["percent"], ats["tier"]) == (100, "A")  # rated again, against the changed Fact bank
    assert (app.llm.asked["extract"], app.llm.asked["rate"]) == (0, 1)


THREE_MUSTS = ratings(("B2B", "met", "arp_spm_4"), ("AI Agents", "met", "arp_spm_1"),
                       ("Event-driven Architecture", "met", "arp_spm_5"))  # 6 of 11 points: a custom CV


def _custom_cv(app, sample_jobs) -> str:
    """Acme AI evaluated at 55% and given a custom CV keeping two of the senior role's bullets (not arp_spm_5, the
    one proving event-driven architecture), which the AI reads at 36%; its uid."""
    app.ingest(sample_jobs)
    uid = evaluated(app, "Acme AI", ACME_REQUIREMENTS, THREE_MUSTS)
    bullet = {b.id: b.text for b in app.profile.bullets}
    app.llm.payload["roles"] = {"arp_spm": [
        {"source_id": "arp_spm_1", "text": bullet["arp_spm_1"]}, {"source_id": "arp_spm_4", "text": bullet["arp_spm_4"]}]}
    app.prepare(uid, check_live=False)
    return uid


def test_rescoring_keeps_the_match_before_and_after_tailoring_working_both_out_again(workspace, app, sample_jobs):
    uid = _custom_cv(app, sample_jobs)
    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["decision"], tailoring["before"], tailoring["after"]) == ("CUSTOM_CV", 55, 36)

    app = edit_fact_bank(workspace, *GENERATIVE)
    app.llm = ats_ai(ACME_REQUIREMENTS, THREE_MUSTS + ratings(("Payments", "partly_met", "arp_spm_4")))
    app.rescore()

    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    # the master CV: 6.5 of 11 points; the Tailored CV, without arp_spm_5, can't show event-driven architecture: 4.5
    assert (tailoring["decision"], tailoring["before"], tailoring["after"]) == ("CUSTOM_CV", 59, 41)
    eda = next(r for r in tailoring["tailored"]["requirements"] if r["skill"] == "Event-driven Architecture")
    assert eda["rating"] == "unknown"
    assert tailoring["cv"] == Path(app.tracker.job(uid)["cv_version"]).name


def test_a_tailored_cv_that_cant_be_read_again_is_marked_as_having_no_up_to_date_after_value(
        workspace, app, sample_jobs):
    uid = _custom_cv(app, sample_jobs)
    Path(app.tracker.job(uid)["cv_version"]).with_suffix(".json").unlink()  # as for a CV tailored before this was kept

    app = edit_fact_bank(workspace, *GENERATIVE)
    app.llm = ats_ai(ACME_REQUIREMENTS, THREE_MUSTS + ratings(("Payments", "partly_met", "arp_spm_4")))
    app.rescore()

    shown = gmj_in_process("show", uid[:8])
    assert shown.exit_code == 0, shown.output
    assert (f"  Before → after tailoring: 59% → no value yet. Your scores were worked out again since your Tailored CV "
            f"was matched, and it can't be read again: `gmj cv tailor {uid[:8]}` makes an up-to-date one.") \
        in shown.output.splitlines()


def test_a_prepared_job_that_still_qualifies_stays_ready_to_apply_after_rescoring(workspace, app, sample_jobs, tmp_path):
    app.ingest(sample_jobs)
    app.evaluate()
    assert gmj_in_process("run-daily", "--from-file", str(jobs_file(tmp_path, 0))).exit_code == 0
    acme = job_of(app, "Acme AI")
    assert acme["stage"] == "prepared"
    notes = acme["notes"]

    app = edit_fact_bank(workspace, *GENERATIVE)
    app.rescore()

    acme = job_of(app, "Acme AI")
    assert (acme["stage"], acme["notes"], ats_of(acme)["percent"]) == ("prepared", notes, 79)
    assert acme["uid"] in [r["uid"] for r in app.apply_queue("assisted")]


def test_jobs_past_applying_keep_the_scores_they_were_applied_or_closed_with(workspace, app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    applied, closed = job_of(app, "Acme AI"), job_of(app, "PayLatam")
    app.tracker.record_application(applied["uid"], submission_status="Submitted", current_status="Applied")
    app.tracker.update_job(applied["uid"], stage="applied")
    app.tracker.update_job(closed["uid"], stage="closed", notes="closed before applying: posting removed")
    kept = {uid: (app.tracker.job(uid)["fit_explanation"], app.tracker.job(uid)["ats_explanation"])
            for uid in (applied["uid"], closed["uid"])}

    app = edit_fact_bank(workspace, *GENERATIVE)
    done = app.rescore()
    app.rescore([applied["uid"], closed["uid"]], force=True)
    app.evaluate([applied["uid"], closed["uid"]], force=True)

    assert not {applied["uid"], closed["uid"]} & set(done["rescored"] + done["rechecked"])
    for uid, (fit, ats) in kept.items():
        job = app.tracker.job(uid)
        assert (job["fit_explanation"], job["ats_explanation"]) == (fit, ats)
    assert (app.tracker.job(applied["uid"])["stage"], app.tracker.job(closed["uid"])["stage"]) == ("applied", "closed")
    assert ("These scores were worked out before your Fact bank changed; they are kept as they were, as an Application "
            "was made for this Job.") in gmj_in_process("show", applied["uid"][:8]).output.splitlines()


def test_a_forced_re_evaluation_keeps_the_match_before_and_after_tailoring(app, sample_jobs):
    uid = _custom_cv(app, sample_jobs)

    app.evaluate([uid], force=True)  # `gmj evaluate <id>`

    tailoring = ats_of(app.tracker.job(uid))["tailoring"]
    assert (tailoring["decision"], tailoring["before"], tailoring["after"]) == ("CUSTOM_CV", 55, 36)


def test_a_job_scored_before_inputs_were_recorded_reads_stale_and_is_rescored(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    acme = job_of(app, "Acme AI")
    fit, ats = fit_of(acme), ats_of(acme)
    del fit["inputs"], ats["inputs"]
    app.tracker.update_job(acme["uid"], fit_explanation=fit, ats_explanation=ats)  # as an older tracker holds it

    # no AI here: a rough estimate never reads the AI's ratings, so the way they are read isn't one of its inputs
    assert app.stale(job_of(app, "Acme AI")) == ["fact_bank", "master_cv", "answers", "preferences"]
    assert acme["uid"] in app.rescore()["rescored"]
    assert app.stale(job_of(app, "Acme AI")) == []


def test_a_new_master_cv_makes_the_ats_match_stale_and_rescoring_reads_it(workspace, app, sample_jobs):
    from give_me_jobs.cv.render import render_cv
    from give_me_jobs.cv.tailor import base_cv
    app.ingest(sample_jobs)
    app.evaluate()  # no AI: 79%, the master CV never names technical product management
    cv = base_cv(app.profile)
    cv["skills"]["Product Management"].append("Technical Product Management")  # the Fact bank proves it
    render_cv(cv, workspace / "profile" / "master_cv.docx")

    app = cv_at(workspace, "master_cv.docx")
    assert app.stale(job_of(app, "Acme AI")) == ["master_cv"]
    app.rescore()

    ats = ats_of(job_of(app, "Acme AI"))
    assert (ats["percent"], ats["points"], ats["out_of"]) == (85, 33, 39)  # 2 points more, named by the new CV
    assert app.stale(job_of(app, "Acme AI")) == []


def test_a_job_scored_before_explanations_were_stored_reads_stale_and_is_rescored(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    acme = job_of(app, "Acme AI")
    app.tracker.update_job(acme["uid"], fit_explanation=None, ats_explanation=None)  # only its score and breakdown

    assert app.stale(job_of(app, "Acme AI")) == ["fact_bank", "preferences"]
    assert acme["uid"] in app.rescore()["rescored"]
    assert (app.stale(job_of(app, "Acme AI")), ats_of(job_of(app, "Acme AI"))["percent"]) == ([], 79)


def test_show_says_when_scores_are_out_of_date_and_gmj_rescore_brings_them_up_to_date(workspace, app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    uid = job_of(app, "Acme AI")["uid"]
    edit_fact_bank(workspace, *GENERATIVE)
    out_of_date = (f"Out of date: these scores were worked out before your Fact bank changed. The next Run works them "
                   f"out again, or now: gmj rescore {uid[:8]}")

    before = gmj_in_process("show", uid[:8])
    rescored = gmj_in_process("rescore")
    after = gmj_in_process("show", uid[:8])

    assert before.exit_code == 0 and out_of_date in before.output.splitlines()
    assert rescored.exit_code == 0, rescored.output
    assert rescored.output.splitlines()[0].startswith("Fit score, ATS match and checks worked out again for ")
    assert f"  {uid[:8]}  Acme AI — Senior Product Manager, AI Platform" in rescored.output.splitlines()
    assert "Out of date" not in after.output
    assert "ATS match: 79% · Rough estimate (no AI)" in after.output.splitlines()
    assert gmj_in_process("rescore").output.strip() == "Every score is up to date: nothing to rescore."


def test_gmj_rescore_with_a_job_id_rescores_that_job_unless_it_is_past_applying_or_never_scored(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    acme, old = job_of(app, "Acme AI"), job_of(app, "OldCo")  # OldCo's posting is too old: it was filtered out
    app.tracker.update_job(job_of(app, "PayLatam")["uid"], stage="applied")

    one = gmj_in_process("rescore", acme["uid"][:8])
    applied = gmj_in_process("rescore", job_of(app, "PayLatam")["uid"][:8])
    filtered = gmj_in_process("rescore", old["uid"][:8])

    assert one.output.splitlines()[0] == "Fit score, ATS match and checks worked out again for 1 Job:"
    assert applied.output.strip() == "Not rescored: an Application was made for this Job, so it keeps the scores it had then."
    assert filtered.output.strip() == (f"Not rescored: this Job was filtered out, so its scores aren't kept up to "
                                       f"date (`gmj evaluate {old['uid'][:8]}` evaluates it from the start).")


# board-moves 04: a stage the Candidate chose stays when the scores are worked out again; the scores still update
def test_a_job_you_held_in_review_stays_there_while_its_score_changes(workspace, app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    app.actions.place(job_of(app, "Acme AI")["uid"], "review")

    app = _prefer(workspace, fit={"weights": {"pm_responsibilities": 35, "company_strategy": 0}})
    app.rescore()

    acme = job_of(app, "Acme AI")
    assert (acme["stage"], fit_of(acme)["total"]) == ("review", 97)


def test_a_job_you_chose_to_apply_to_yourself_stays_yours_when_it_would_now_be_a_low_fit(workspace, app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    app.actions.place(job_of(app, "Acme AI")["uid"], "manual")

    app = _prefer(workspace, apply_threshold=98, review_threshold=95)
    app.rescore()

    assert job_of(app, "Acme AI")["stage"] == "manual"
    app.actions.put_back(job_of(app, "Acme AI")["uid"])
    app.rescore(force=True)
    assert job_of(app, "Acme AI")["stage"] == "low_fit"  # back with the agent, it earns the stage its score earns
