"""Runs the real Playwright engine against a local Greenhouse-style form (skipped if Chromium isn't installed)."""
from dataclasses import replace
from pathlib import Path

import pytest

from give_me_jobs.apply import engine
from give_me_jobs.apply.fields import Context

FORM = (Path(__file__).parent / "fixtures" / "form.html").resolve().as_uri()


def _chromium_ok():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _chromium_ok(), reason="playwright chromium not installed")


def _ctx(app, tmp_path, **answers):
    cv = tmp_path / "cv.docx"
    cv.write_bytes(b"PK fake docx")
    a = app.s.answers
    for k, v in answers.items():
        sec, key = k.split("__")
        a[sec][key] = v
    return Context(answers=a, contact=app.profile.data["contact"], years_pm=6, cv_path=str(cv), cover_path=None,
                   source="greenhouse", approved={})


JOB = {"uid": "test1234abcd", "company": "Acme AI", "title": "Senior Product Manager, AI Platform", "ats": "greenhouse",
       "apply_url": FORM, "url": FORM}


def test_blocks_on_unknown_sensitive_answers(app, tmp_path):
    res = engine.apply_to_job(JOB, _ctx(app, tmp_path), "auto", app.s)
    assert res.status == "blocked"
    reasons = " ".join(b["reason"] for b in res.blocks)
    assert "sponsorship" in reasons and "privacy" in reasons


def test_dry_run_fills_without_submitting(app, tmp_path):
    c = _ctx(app, tmp_path, work_eligibility__requires_sponsorship_us_uk_eu=False, consents__accept_privacy_policy_to_apply=True)
    res = engine.apply_to_job(JOB, c, "dry_run", app.s)
    assert res.status == "prepared", res.detail
    labels = {f["label"]: f["value"] for f in res.filled}
    assert labels["First Name *"] == "Marina"
    assert not any("Gender" in l for l in labels)            # optional demographic skipped
    assert not any("job alerts" in l for l in labels)        # marketing never ticked


def test_auto_submits_and_requires_confirmation(app, tmp_path):
    c = _ctx(app, tmp_path, work_eligibility__requires_sponsorship_us_uk_eu=False, consents__accept_privacy_policy_to_apply=True)
    res = engine.apply_to_job(JOB, c, "auto", app.s)
    assert res.status == "submitted", res.detail
    assert res.employer_app_id == "GH-48213"
    assert any(s.endswith("_confirmation.png") for s in res.screenshots)


def test_wrong_page_is_refused(app, tmp_path):
    job = dict(JOB, title="Head of Growth Marketing Europe")
    res = engine.apply_to_job(job, _ctx(app, tmp_path), "auto", app.s)
    assert res.status == "blocked" and "title" in res.detail


def test_full_pipeline_block_answer_submit(app, sample_jobs):
    """discover -> evaluate -> apply(auto) blocks on sensitive questions -> answer -> submit with confirmation -> no duplicate."""
    job = sample_jobs[0]
    job.apply_url = FORM
    app.ingest([job])
    app.evaluate()
    uid = app.tracker.jobs(stage="qualified")[0]["uid"]

    r1 = app.apply(uid, mode="auto")
    assert r1["status"] == "blocked"
    qs = app.tracker.open_questions(uid)
    assert {q["reason"].split(" —")[0] for q in qs} >= {"visa sponsorship"}
    for q in qs:  # the Candidate answers in the CLI (gmj answer <id> "...") or on the board
        app.actions.answer(q["id"], "No" if "sponsorship" in q["question"].lower() else "Yes")
    assert app.tracker.job(uid)["stage"] == "qualified"  # the last answer unblocked it

    r2 = app.apply(uid, mode="auto")
    assert r2["status"] == "submitted", r2
    rec = app.tracker.applications("a.job_uid=?", (uid,))[0]
    assert rec["submission_status"] == "Submitted" and rec["employer_app_id"] == "GH-48213"
    assert rec["cv_version"].endswith(".docx") and rec["follow_up_date"]
    assert app.apply(uid, mode="auto")["status"] == "skipped"   # never twice


def test_an_answer_you_reuse_fills_the_same_question_on_another_application(app, sample_jobs):
    first = sample_jobs[0]
    second = replace(first, external_id="acme-robotics-1", company="Acme Robotics")  # the same form, another employer
    first.apply_url = second.apply_url = FORM
    app.ingest([first, second])
    app.evaluate()
    assert app.apply(first.uid, mode="auto")["status"] == "blocked"
    for q in app.tracker.open_questions(first.uid):  # gmj answer <id> "..." --remember
        app.actions.answer(q["id"], "No" if "sponsorship" in q["question"].lower() else "Yes", remember=True)

    r = app.apply(second.uid, mode="auto")

    assert r["status"] == "submitted", r
    assert not app.tracker.open_questions(second.uid)


def test_account_portals_go_to_manual_queue(app, sample_jobs):
    job = sample_jobs[2]
    job.ats, job.apply_url = "workday", "https://acme.wd5.myworkdayjobs.com/x"
    app.ingest([job])
    app.evaluate()
    uid = app.tracker.jobs(where="company='PayLatam'")[0]["uid"]
    app.tracker.update_job(uid, cv_version="x.docx")
    r = app.apply(uid, mode="auto")
    assert r["status"] == "manual"
    assert app.tracker.job(uid)["stage"] == "manual"
