"""The suite runs on the fictional example candidate (profile.example/) and never touches the personal profile."""
from pathlib import Path

import pytest

from give_me_jobs.cv import ats
from give_me_jobs.cv.parse import parse

ROOT = Path(__file__).resolve().parents[1]


def test_workspace_never_reads_the_personal_profile(app, sample_jobs, personal_profile_reads):
    """A whole offline Run in the test workspace uses the example candidate; the personal profile is never opened."""
    app.ingest(sample_jobs)
    app.evaluate()
    pay = next(r for r in app.tracker.jobs(where="company=?", params=("PayLatam",)))
    assert app.prepare(pay["uid"], check_live=False)["status"] == "prepared"
    assert app.s.answers["work_eligibility"] and app.s.stories["stories"]
    assert app.profile.data["contact"]["full_name"] == "Marina Costa Ventura"
    assert personal_profile_reads == []


def test_example_cv_is_a_clean_single_column_text_pdf_of_the_example_candidate(app):
    doc = parse(app.s.path("master_cv"))
    assert doc.fmt == "pdf" and "Marina Costa Ventura" in doc.text
    checks = ats.parsing_checks(doc, app.profile)  # includes single column and every employer/title as text
    assert [c for c in checks if c.status != "pass"] == []


def test_reading_the_personal_profile_is_refused(personal_profile_reads):
    probe = ROOT / "profile" / "no-such-file.yaml"  # never a real file, so a broken guard still reads nothing
    with pytest.raises(PermissionError):
        open(probe, encoding="utf-8")
    assert len(personal_profile_reads) == 1
    personal_profile_reads.clear()  # the refusal is what this test is about
