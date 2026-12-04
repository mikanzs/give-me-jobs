"""Jobspresso as a job site, and We Work Remotely gone (more-sources 02).
Seam 1: a Run's discovery against a throwaway workspace, fed a recorded Jobspresso feed instead of the network."""
from pathlib import Path

import yaml

from give_me_jobs.config import read_settings
from give_me_jobs.sources import discover

from helpers import FakeBoards

FEED_URL = "https://jobspresso.co/jobs/feed/"
FEED = (Path(__file__).parent / "fixtures" / "jobspresso_feed.xml").read_text(encoding="utf-8")


def _only_jobspresso(workspace) -> None:
    sources = yaml.safe_load((workspace / "config" / "settings.yaml").read_text(encoding="utf-8"))["search"]["sources"]
    local = {"search": {"sources": {name: name == "jobspresso" for name in sources}}}
    (workspace / "config" / "settings.local.yaml").write_text(yaml.safe_dump(local), encoding="utf-8")


def test_a_run_keeps_only_the_product_roles_from_the_jobspresso_feed_with_their_posting_dates(workspace):
    _only_jobspresso(workspace)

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


def _source_options(board) -> list[str]:
    response = board.get("/api/preferences")
    assert response.status_code == 200, response.text
    [sources] = [f for s in response.json()["sections"] for f in s["fields"] if f["key"] == "sources"]
    return [o["label"] for o in sources["options"]]


def test_the_preferences_page_offers_jobspresso_and_no_longer_we_work_remotely(board):
    options = _source_options(board)

    assert "Jobspresso" in options
    assert "We Work Remotely" not in options


def test_we_work_remotely_is_gone_from_the_shared_settings_and_the_readme():
    root = Path(__file__).parent.parent
    settings = yaml.safe_load((root / "config" / "settings.yaml").read_text(encoding="utf-8"))

    assert "weworkremotely" not in settings["search"]["sources"]
    readme = (root / "README.md").read_text(encoding="utf-8")
    before, guide = readme.split("## Sites the agent can't read", 1)
    guide, after = guide.split("\n## ", 1)  # up to the next section
    rest = before + after
    assert "WWR" not in rest and "We Work Remotely" not in rest  # named only where the sites left out are (05)
    assert "**We Work Remotely**: applying through it needs a paid plan." in guide
    assert "Jobspresso" in readme
