"""The source check: what each watched company board answered, faked at the board's JSON interface."""
import pytest

from give_me_jobs.config import load_settings
from give_me_jobs.sources import discover
from helpers import FakeBoards, boards_answering, gmj_in_process, watch_only


@pytest.fixture()
def watch(workspace):
    """Write a watchlist into the throwaway workspace (job sites off) and run the source check against fake boards."""

    def run(companies: list[dict], answers: dict) -> dict:
        watch_only(workspace, companies)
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


def test_an_empty_smartrecruiters_board_says_it_may_not_exist(watch):
    report = watch([{"name": "Maybe Co", "ats": "smartrecruiters", "token": "maybeco"}],
                   {"https://api.smartrecruiters.com/v1/companies/maybeco/postings": {"content": [], "totalFound": 0}})
    assert report["smartrecruiters:maybeco"] == (
        "ok, 0 open roles (SmartRecruiters can't tell an unknown board from an empty one)")


def test_gmj_sources_check_prints_one_line_per_board_with_its_outcome(workspace, monkeypatch):
    watch_only(workspace, [{"name": "Gone Co", "ats": "greenhouse", "token": "goneco"},
                           {"name": "Quiet Co", "ats": "lever", "token": "quietco"},
                           {"name": "Busy Co", "ats": "ashby", "token": "busyco"},
                           {"name": "Odd Co", "ats": "taleo", "token": "oddco"}])
    boards_answering(monkeypatch, {
        "https://api.lever.co/v0/postings/quietco": [],
        "https://api.ashbyhq.com/posting-api/job-board/busyco": {"jobs": [{"id": "pm-1", "title": "Product Manager"}]}})

    done = gmj_in_process("sources", "check")

    assert done.exit_code == 0, done.output
    lines = dict(line.split(None, 1) for line in done.output.splitlines() if line.strip())
    assert lines == {"greenhouse:goneco": "board not found (check the ats and token in config/companies.yaml)",
                     "lever:quietco": "ok, 0 open roles",
                     "ashby:busyco": "ok, 1 role",
                     "taleo:oddco": "unsupported ats"}
