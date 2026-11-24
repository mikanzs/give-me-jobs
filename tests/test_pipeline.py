import json

from give_me_jobs.cv import ats
from give_me_jobs.cv.guard import check_text
from give_me_jobs.cv.tailor import light_optimize, output_name
from give_me_jobs.scoring import heuristic


def _by_company(app, name):
    return next(r for r in app.tracker.jobs(where="company=?", params=(name,)))


def test_ingest_dedupes_across_sources(app, sample_jobs):
    st = app.ingest(sample_jobs)
    assert st["duplicate"] == 1  # Remotive copy of the Acme AI Greenhouse job
    acme = _by_company(app, "Acme AI")
    assert acme["source"] == "greenhouse"


def test_evaluate_stages(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    stage = {r["company"]: r["stage"] for r in app.tracker.jobs(where="1=1")}
    assert stage["Acme AI"] == "qualified"
    assert stage["PayLatam"] == "qualified"
    assert stage["BuildFast"] == "qualified"
    assert stage["Gringo Corp"] == "filtered_out"      # US only
    assert stage["DevTools Inc"] == "filtered_out"     # must be located in US
    assert stage["Banco Grande"] == "filtered_out"     # hybrid
    assert stage["SaaSy"] == "filtered_out"            # product marketing
    assert stage["OldCo"] == "filtered_out"            # stale
    assert stage["Trappy"] == "review"                 # prompt injection -> never auto
    assert stage["TimeZoneCo"] == "review"             # eligibility only LIKELY
    assert stage["DataGmbH"] in ("low_fit", "review")  # German required


def test_score_respects_weights(app, sample_jobs):
    j = sample_jobs[0]
    fit = heuristic(j.title, j.description, "primary", app.profile, app.tax, app.fit_prefs)
    assert 0 <= fit.total <= 100
    for k, w in app.fit_prefs.weights.items():
        assert 0 <= fit.parts[k] <= w


def test_cv_assessment_and_light_tailoring(app, sample_jobs, workspace):
    app.ingest(sample_jobs)
    app.evaluate()
    acme = _by_company(app, "Acme AI")
    a = app.assess_cv(acme["uid"])
    assert a.decision in (ats.READY, ats.LIGHT, ats.CUSTOM)
    assert all(c.status == "pass" for c in a.parsing), [c for c in a.parsing if c.status != "pass"]
    assert "SaaS" in a.gaps            # not verified in the fact bank -> must not be added
    cv = light_optimize(app.profile, app.tax, acme["description"], a.addable)
    text = json.dumps(cv)
    assert "SaaS" not in text          # gap never inserted
    bullets = [b for e in cv["experience"] for r in e["roles"] for b in r["bullets"]]
    assert sorted(bullets) == sorted(b.text for b in app.profile.bullets)  # same facts, only reordered


def test_prepare_renders_docx_and_parses_clean(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    pay = _by_company(app, "PayLatam")
    r = app.prepare(pay["uid"], check_live=False)
    assert r["status"] == "prepared"
    if r["decision"] != ats.READY:
        assert r["cv"].endswith(".docx")
        assert "PayLatam_ProductManagerPaymentsPlatform_CV_" in r["cv"]
        from pathlib import Path
        from give_me_jobs.cv.parse import parse
        checks = ats.parsing_checks(parse(Path(r["cv"])), app.profile)
        bad = [c for c in checks if c.status == "fail"]
        assert not bad, bad


def test_fabrication_guard(app):
    src = "Reduced the nightly sales data load from 5 hours to 50 minutes by tuning PostgreSQL queries and indexes."
    assert check_text(src, src, app.profile, app.tax) == []
    bad = "Reduced the nightly sales data load by 85% using Snowflake and dbt."
    v = check_text(bad, src, app.profile, app.tax, jd="Experience with Snowflake and dbt is required.")
    assert any("85" in x for x in v)
    assert any("Snowflake" in x for x in v)
    assert any("SaaS" in x for x in check_text("Built B2B SaaS products.", src, app.profile, app.tax))


def test_apply_guards(app, sample_jobs):
    app.ingest(sample_jobs)
    app.evaluate()
    trappy = _by_company(app, "Trappy")
    assert app.can_apply(trappy, "auto")       # review + injection -> refused
    tz = _by_company(app, "TimeZoneCo")
    assert "eligibility" in app.can_apply(tz, "auto")
    acme = _by_company(app, "Acme AI")
    assert app.can_apply(acme, "auto") is None
    app.tracker.record_application(acme["uid"], submission_status="Submitted", application_date="2026-01-01")
    assert "already applied" in app.can_apply(app.tracker.job(acme["uid"]), "auto")


def test_filenames():
    assert output_name("Acme AI", "Senior Product Manager, AI").startswith("AcmeAI_SeniorProductManagerAI_CV_")


def test_cs_degree_check_names_the_candidates_own_degree(app, sample_jobs):
    pay = next(j for j in sample_jobs if j.company == "PayLatam")
    pay.description += "\nRequirements\n- Bachelor's degree in Computer Science or equivalent experience\n"
    app.ingest([pay])
    app.evaluate()
    a = app.assess_cv(_by_company(app, "PayLatam")["uid"])
    check = next(c for c in a.qualification if c.name == "degree_field")
    assert check.status == "warn" and "Economics" in check.detail  # the example candidate's degree, from the Fact bank
