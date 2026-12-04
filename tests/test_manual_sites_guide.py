"""The guide for the sites the agent can't read: a README section, opened from the Preferences sources list.
Seam 2: the board's JSON interface (and the page it links to), in-process, against a throwaway workspace."""
from pathlib import Path

from give_me_jobs import wording
from give_me_jobs.board import guide

from helpers import sources_field

ROOT = Path(__file__).parent.parent
MANUAL = ["Apply Chill", "Indeed Brasil", "Built In", "Welcome to the Jungle", "Dynamite Jobs", "Wellfound",
          "stealth startups", "Y Combinator Jobs", "Work at a Startup", "Techstars Jobs"]
LEFT_OUT = ["We Work Remotely", "Hired", "FlexJobs", "VentureLoop", "startup.jobs", "Fiverr Pro", "Upwork", "Contra",
            "Toptal", "Braintrust", "GrowthRoles", "Just Remote", "Landing.jobs", "EU-Startups Jobs"]


def test_the_readme_says_how_to_use_each_site_the_agent_cant_read_and_why_others_are_left_out():
    section = guide.section(ROOT)

    assert "gmj add <url>" in section and "alerts" in section
    for site in MANUAL + LEFT_OUT:
        assert site in section, site
    assert "docs/research/job-sources.md" in section


def test_the_preferences_sources_list_links_to_the_guide_which_the_board_serves(board):
    link = sources_field(board)["link"]

    assert link == {"label": "How to use the sites the agent can't read", "href": wording.MANUAL_SITES_ADDRESS}
    page = board.get(link["href"])
    assert page.status_code == 200, page.text
    assert page.headers["content-type"].startswith("text/html")
    for site in MANUAL + LEFT_OUT:
        assert site in page.text, site
    assert "gmj add &lt;url&gt;" in page.text  # shown as written, never as markup
    assert "<script" not in page.text
