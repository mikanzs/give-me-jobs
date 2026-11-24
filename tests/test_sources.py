"""The source check: what each watched company board answered, faked at the board's JSON interface."""
import httpx
import pytest
import yaml

from give_me_jobs.config import load_settings
from give_me_jobs.sources import discover


class FakeBoards:
    """Stands in for the HTTP client: answers board API URLs from a table, 404 for anything else."""

    def __init__(self, answers: dict):
        self.answers = answers

    def get_json(self, url, params=None):
        if url in self.answers:
            return self.answers[url]
        request = httpx.Request("GET", url)
        raise httpx.HTTPStatusError("404 Not Found", request=request, response=httpx.Response(404, request=request))

    def get_text(self, url, params=None):
        return self.get_json(url, params)


@pytest.fixture()
def watch(workspace):
    """Write a watchlist into the throwaway workspace (job sites off) and run the source check against fake boards."""
    (workspace / "config" / "settings.local.yaml").write_text(yaml.safe_dump({"search": {"sources": {
        name: False for name in ("remotive", "remoteok", "himalayas", "jobicy", "getonbrd", "weworkremotely")}}}))

    def run(companies: list[dict], answers: dict) -> dict:
        (workspace / "config" / "companies.yaml").write_text(yaml.safe_dump({"companies": companies}))
        _, report = discover(load_settings(workspace), http=FakeBoards(answers))
        return report

    return run


def test_board_that_does_not_exist_reads_as_not_found(watch):
    report = watch([{"name": "Gone Co", "ats": "greenhouse", "token": "goneco"}], {})
    assert report["greenhouse:goneco"].startswith("board not found")


def test_board_that_exists_without_openings_reads_as_ok_with_zero_open_roles(watch):
    report = watch([{"name": "Quiet Co", "ats": "lever", "token": "quietco"}],
                   {"https://api.lever.co/v0/postings/quietco": []})
    assert report["lever:quietco"] == "ok, 0 open roles"


def test_board_with_openings_reads_as_ok_with_its_role_count(watch):
    listed = [{"id": f"job-{n}", "title": "Product Manager"} for n in range(3)]
    report = watch([{"name": "Busy Co", "ats": "ashby", "token": "busyco"}],
                   {"https://api.ashbyhq.com/posting-api/job-board/busyco":
                    {"jobs": listed + [{"id": "hidden", "title": "Draft", "isListed": False}]}})
    assert report["ashby:busyco"] == "ok, 3 roles"
