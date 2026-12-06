"""Product Jobs Anywhere as a job site (more-sources 03).
Seam 1: a Run's discovery and intake against a throwaway workspace, fed recorded Product Jobs Anywhere region pages
(fictional companies, the real markup) and ATS answers instead of the network."""
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

from give_me_jobs.config import read_settings
from give_me_jobs.filters import location_tags
from give_me_jobs.sources import discover

from helpers import FakeBoards, only_source, sources_field

FIXTURES = Path(__file__).parent / "fixtures"
LATAM_URL = "https://productjobsanywhere.com/jobs/product-managers/latam/"
WORLDWIDE_URL = "https://productjobsanywhere.com/jobs/product-managers/worldwide/"
PAGES = {LATAM_URL: (FIXTURES / "productjobsanywhere_latam.html").read_text(encoding="utf-8"),
         WORLDWIDE_URL: (FIXTURES / "productjobsanywhere_worldwide.html").read_text(encoding="utf-8")}
TAG = "?utm_source=ProductJobsAnywhere"


def _days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


def test_a_run_reads_both_region_pages_once_and_each_listing_becomes_a_job_with_its_tagged_ats_link(workspace):
    only_source(workspace, "productjobsanywhere")
    http = FakeBoards(PAGES)  # every ATS answers 404 here: the listings still come through, without a description

    jobs, report = discover(read_settings(workspace), http=http)

    assert report == {"productjobsanywhere": "ok, 4 roles"}  # the role listed on both pages counts once
    assert [(j.source, j.company, j.title, j.location, j.workplace, j.ats, j.apply_url) for j in jobs] == [
        ("productjobsanywhere", "Example Pay", "Senior Product Manager - Payments", "EMEA, LATAM, North America",
         "remote", "ashby", "https://jobs.ashbyhq.com/examplepay/11111111-1111-4111-8111-111111111111/" + TAG),
        ("productjobsanywhere", "Sample Market", "Product Manager, Growth", "LATAM, North America", "remote",
         "greenhouse", "https://job-boards.greenhouse.io/samplemarket/jobs/4000001" + TAG),
        ("productjobsanywhere", "Demo Cloud", "Product Lead & Strategy", "Worldwide", "remote", "unknown",
         "https://careers.democloud.example/jobs/77-product-lead/" + TAG),
        ("productjobsanywhere", "Trial Labs", "Senior Product Manager, Platform", "Worldwide", "remote", "lever",
         "https://jobs.lever.co/triallabs/22222222-2222-4222-8222-222222222222" + TAG)]
    assert all(j.url == j.apply_url for j in jobs)
    assert [j.external_id for j in jobs] == ["pja0001", "pja0002", "pja0003", "pja0004"]
    # the page words a posting's age ("Today", "2 weeks ago"): the latest date those words allow, never too old
    assert [j.published_at for j in jobs] == [_days_ago(0), _days_ago(4), _days_ago(14), _days_ago(30)]


@pytest.mark.parametrize("age, days", [
    ("an hour ago", 0), ("5 hours ago", 0), ("a minute ago", 0), ("12 minutes ago", 0), ("1 year ago", 365),
    ("2 years ago", 730)])
def test_a_posting_age_in_hours_means_today_and_in_years_the_latest_date_the_words_allow(workspace, age, days):
    only_source(workspace, "productjobsanywhere")
    pages = {**PAGES, LATAM_URL: PAGES[LATAM_URL].replace('text-gray-400">Today<', f'text-gray-400">{age}<')}

    jobs, _ = discover(read_settings(workspace), http=FakeBoards(pages))

    assert jobs[0].published_at == _days_ago(days)


def test_a_page_whose_layout_is_not_recognised_fails_the_source_for_that_run_rather_than_finding_no_roles(workspace):
    only_source(workspace, "productjobsanywhere")
    redesigned = {**PAGES, WORLDWIDE_URL: PAGES[WORLDWIDE_URL].replace("relative flex flex-col", "card")}

    jobs, report = discover(read_settings(workspace), http=FakeBoards(redesigned))

    assert jobs == []
    assert report["productjobsanywhere"].startswith("error: ")
    assert "page layout not recognised" in report["productjobsanywhere"]


PAY_ID, LABS_ID = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
ATS_ANSWERS = {
    "https://api.ashbyhq.com/posting-api/job-board/examplepay": {"jobs": [
        {"id": "33333333-3333-4333-8333-333333333333", "title": "Office Manager", "descriptionPlain": "Not this one."},
        {"id": PAY_ID, "title": "Senior Product Manager - Payments", "location": "Remote - Brazil",
         "workplaceType": "Remote", "publishedAt": "2026-11-20T12:00:00Z",
         "jobUrl": f"https://jobs.ashbyhq.com/examplepay/{PAY_ID}",
         "descriptionPlain": "Example Pay builds payment tools for small shops across Latin America.",
         "compensation": {"compensationTierSummary": "USD 90K - 110K"}}]},
    "https://boards-api.greenhouse.io/v1/boards/samplemarket/jobs/4000001": {
        "id": 4000001, "title": "Product Manager, Growth", "location": {"name": "Remote, Americas"},
        "first_published": "2026-11-25T09:00:00-03:00", "absolute_url": "https://samplemarket.example/careers/4000001",
        "content": "&lt;p&gt;Sample Market runs a marketplace for second-hand furniture.&lt;/p&gt;"},
    f"https://api.lever.co/v0/postings/triallabs/{LABS_ID}": {
        "id": LABS_ID, "text": "Senior Product Manager, Platform", "createdAt": 1762000000000,
        "categories": {"location": "Remote"}, "hostedUrl": f"https://jobs.lever.co/triallabs/{LABS_ID}",
        "descriptionPlain": "Trial Labs runs clinical-trial software for research teams."},
}


def test_the_full_description_comes_from_the_hiring_system_when_the_link_is_a_supported_board(workspace):
    only_source(workspace, "productjobsanywhere")

    jobs, report = discover(read_settings(workspace), http=FakeBoards({**PAGES, **ATS_ANSWERS}))

    assert report == {"productjobsanywhere": "ok, 4 roles"}
    pay, market, cloud, labs = jobs
    assert pay.description == "Example Pay builds payment tools for small shops across Latin America."
    assert market.description == "Sample Market runs a marketplace for second-hand furniture."
    assert labs.description == "Trial Labs runs clinical-trial software for research teams."
    assert cloud.description == ""  # not a board the agent can read: the listing alone
    # the hiring system's own date, location, workplace and pay are the Job's; the listing's region chips become tags;
    # the tagged link stays the apply URL
    assert (pay.published_at, pay.location, pay.workplace, pay.salary) == (
        "2026-11-20", "Remote - Brazil", "remote", "USD 90K - 110K")
    assert (market.published_at, market.location, market.workplace) == ("2026-11-25", "Remote, Americas", "")
    assert (labs.published_at, labs.location, labs.workplace) == ("2025-11-01", "Remote", "")
    assert {"EMEA", "LATAM", "North America"} <= set(pay.tags) and "Worldwide" in labs.tags
    assert (cloud.location, cloud.workplace) == ("Worldwide", "remote")  # no hiring system to read: the listing
    assert pay.apply_url == f"https://jobs.ashbyhq.com/examplepay/{PAY_ID}/" + TAG
    assert all(j.source == "productjobsanywhere" for j in jobs)


def test_a_hybrid_role_in_new_york_listed_under_latam_is_not_eligible(workspace, app):
    only_source(workspace, "productjobsanywhere")
    [pay_board] = [url for url in ATS_ANSWERS if "examplepay" in url]
    office = {**ATS_ANSWERS[pay_board]["jobs"][1], "location": "New York, NY", "workplaceType": "Hybrid",
              "publishedAt": f"{_days_ago(1)}T12:00:00Z",  # recent whatever the day: a stale posting isn't checked
              "descriptionPlain": "Example Pay builds payment tools. Three days a week in our New York office."}
    answers = {**PAGES, **ATS_ANSWERS, pay_board: {"jobs": [office]}}

    jobs, _ = discover(read_settings(workspace), http=FakeBoards(answers))
    pay = jobs[0]
    app.ingest(jobs)
    app.evaluate()

    assert (pay.location, pay.workplace) == ("New York, NY", "hybrid")
    assert "LATAM" in pay.tags  # the listing's region chips, kept as tags only
    [row] = [r for r in app.tracker.jobs() if r["company"] == "Example Pay"]
    assert row["eligibility"] == "INELIGIBLE"
    assert location_tags.tags(row["location"], row["workplace"], row["description"], row["eligibility"]) == []


def test_without_the_hiring_systems_posting_the_region_chips_give_the_location_tags(workspace):
    only_source(workspace, "productjobsanywhere")

    pay, market, cloud, labs = discover(read_settings(workspace), http=FakeBoards(PAGES))[0]

    def names(job):
        return [t.name for t in location_tags.tags(job.location, job.workplace, job.description, "ELIGIBLE")]
    assert names(market) == [location_tags.INTERNATIONAL, location_tags.LATAM]
    assert names(cloud) == [location_tags.INTERNATIONAL, location_tags.ANYWHERE]


def test_a_role_also_on_its_company_board_is_tracked_once(workspace, app):
    only_source(workspace, "productjobsanywhere",
                companies=[{"name": "Example Pay", "ats": "ashby", "token": "examplepay"}])

    jobs, report = discover(read_settings(workspace), http=FakeBoards({**PAGES, **ATS_ANSWERS}))
    stats = app.ingest(jobs)

    assert report == {"ashby:examplepay": "ok, 2 roles", "productjobsanywhere": "ok, 4 roles"}
    assert (stats["new"], stats["duplicate"]) == (5, 1)
    tracked = [(r["company"], r["title"], r["source"]) for r in app.tracker.jobs()]
    assert sorted(tracked) == [
        ("Demo Cloud", "Product Lead & Strategy", "productjobsanywhere"),
        ("Example Pay", "Office Manager", "ashby"),
        ("Example Pay", "Senior Product Manager - Payments", "ashby"),  # the company board's own record
        ("Sample Market", "Product Manager, Growth", "productjobsanywhere"),
        ("Trial Labs", "Senior Product Manager, Platform", "productjobsanywhere")]


def test_product_jobs_anywhere_is_a_preferences_switch_on_by_default_and_named_in_the_readme(board):
    assert "Product Jobs Anywhere" in [o["label"] for o in sources_field(board)["options"]]
    root = Path(__file__).parent.parent
    settings = yaml.safe_load((root / "config" / "settings.yaml").read_text(encoding="utf-8"))
    assert settings["search"]["sources"]["productjobsanywhere"] is True
    assert "Product Jobs Anywhere" in (root / "README.md").read_text(encoding="utf-8")
