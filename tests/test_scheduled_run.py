"""A scheduled Run: `gmj run-daily` as the schedule starts it, in-process, against a fake job board whose posting
applies through the local Greenhouse-style form (a real browser fills it; skipped if Chromium isn't installed)."""
import json
import time
from pathlib import Path

import pytest
import yaml

from helpers import ROOT, boards_answering, gmj_in_process, watch_only

FORM = (ROOT / "tests" / "fixtures" / "form.html").resolve().as_uri()


def _chromium_ok() -> bool:
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _chromium_ok(), reason="playwright chromium not installed")


@pytest.fixture()
def one_qualified_posting(workspace, monkeypatch):
    """Acme AI's board lists one posting the example candidate qualifies for, and its form asks nothing unknown."""
    job = json.loads((ROOT / "tests" / "fixtures" / "sample_jobs.json").read_text(encoding="utf-8"))[0]
    boards_answering(monkeypatch, {"https://api.lever.co/v0/postings/acmeai": [{
        "id": "acme-1001", "text": job["title"], "hostedUrl": "https://jobs.lever.co/acmeai/acme-1001",
        "applyUrl": FORM, "categories": {"location": job["location"]}, "descriptionPlain": job["description"],
        "createdAt": int(time.time() * 1000)}]})
    answers_file = workspace / "profile" / "application_answers.yaml"
    answers = yaml.safe_load(answers_file.read_text(encoding="utf-8"))
    answers["work_eligibility"]["requires_sponsorship_us_uk_eu"] = False
    answers["consents"]["accept_privacy_policy_to_apply"] = True
    answers_file.write_text(yaml.safe_dump(answers, allow_unicode=True), encoding="utf-8")

    def with_apply_mode(mode: str) -> None:
        watch_only(workspace, [{"name": "Acme AI", "ats": "lever", "token": "acmeai"}],
                   apply={"mode": mode}, llm={"provider": "none"})

    return with_apply_mode


def _report(run) -> str:
    return Path(run.output.strip().splitlines()[-1].removeprefix("report: ")).read_text(encoding="utf-8")


def test_a_scheduled_run_in_assisted_mode_fills_the_form_in_dry_run_and_says_so(one_qualified_posting):
    one_qualified_posting("assisted")

    run = gmj_in_process("run-daily", "--scheduled")

    assert run.exit_code == 0, run.output
    assert "→ prepared: form filled, not submitted (dry run)" in run.output  # nobody was waited for
    report = _report(run)
    assert "Submitted (confirmed): **0**" in report
    assert "assisted" in report and "this scheduled Run used dry run" in report


def test_a_scheduled_run_honours_auto_mode_chosen_by_the_candidate(one_qualified_posting):
    one_qualified_posting("auto")

    run = gmj_in_process("run-daily", "--scheduled")

    assert run.exit_code == 0, run.output
    assert "→ submitted" in run.output
    report = _report(run)
    assert "Submitted (confirmed): **1**" in report and "used dry run" not in report
