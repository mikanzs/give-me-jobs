"""Jobspresso as a job site, and We Work Remotely gone (more-sources 02).
Seam 1: a Run's discovery against a throwaway workspace, fed a recorded Jobspresso feed instead of the network."""
from pathlib import Path

import pytest
import yaml

from give_me_jobs.board import guide
from give_me_jobs.config import read_settings
from give_me_jobs.sources import discover

from helpers import FakeBoards, only_source, sources_field

FEED_URL = "https://jobspresso.co/jobs/feed/"
FEED = (Path(__file__).parent / "fixtures" / "jobspresso_feed.xml").read_text(encoding="utf-8")


def test_a_run_keeps_only_the_product_roles_from_the_jobspresso_feed_with_their_posting_dates(workspace):
    only_source(workspace, "jobspresso")

    jobs, report = discover(read_settings(workspace), http=FakeBoards({FEED_URL: FEED}))

    assert report == {"jobspresso": "ok, 2 roles"}
    assert [(j.source, j.company, j.title, j.location, j.published_at, j.url) for j in jobs] == [
        ("jobspresso", "Example Pay", "Senior Product Manager, Payments", "Latin America", "2026-12-02",
         "https://jobspresso.co/job/senior-product-manager-payments-example-pay/"),
        ("jobspresso", "Sample Market", "Growth Owner, Marketplace", "Worldwide", "2026-12-01",
         "https://jobspresso.co/job/growth-owner-marketplace-sample-market/")]  # kept by its Product category
    pay = jobs[0]
    assert pay.external_id == "900001" and pay.workplace == "remote"
    assert pay.description.startswith("Example Pay builds payment tools") and "appeared first on" not in pay.description


@pytest.mark.parametrize("category, kept", [
    ("Product Management", True), ("product", True),
    ("Product Design", False), ("Product Marketing", False), ("Product Support", False)])
def test_a_jobspresso_category_keeps_a_role_only_when_it_names_product_management(workspace, category, kept):
    only_source(workspace, "jobspresso")
    feed = FEED.replace("<category><![CDATA[Product]]></category>", f"<category><![CDATA[{category}]]></category>")

    jobs, _ = discover(read_settings(workspace), http=FakeBoards({FEED_URL: feed}))

    assert ("Growth Owner, Marketplace" in [j.title for j in jobs]) is kept  # a title that alone isn't Product


def test_the_preferences_page_offers_jobspresso_and_no_longer_we_work_remotely(board):
    options = [o["label"] for o in sources_field(board)["options"]]

    assert "Jobspresso" in options
    assert "We Work Remotely" not in options


def test_we_work_remotely_is_gone_from_the_shared_settings_and_the_readme():
    root = Path(__file__).parent.parent
    settings = yaml.safe_load((root / "config" / "settings.yaml").read_text(encoding="utf-8"))

    assert "weworkremotely" not in settings["search"]["sources"]
    readme = (root / "README.md").read_text(encoding="utf-8")
    manual = guide.section(root)  # the section on the sites the agent can't read
    rest = readme.replace(manual, "")
    assert "WWR" not in rest and "We Work Remotely" not in rest  # named only where the sites left out are (05)
    assert "**We Work Remotely**: applying through it needs a paid plan." in manual
    assert "Jobspresso" in readme
