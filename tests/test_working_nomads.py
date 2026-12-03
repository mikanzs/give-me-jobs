"""Working Nomads as a job site, off by default (more-sources 04).
Seam 1: a Run's discovery against a throwaway workspace, fed a recorded Working Nomads API answer (fictional companies,
the real shape) instead of the network. Seam 2: the Preferences page's JSON."""
import json
from pathlib import Path

import yaml

from give_me_jobs.config import read_settings
from give_me_jobs.sources import discover

from helpers import FakeBoards

API_URL = "https://www.workingnomads.com/api/exposed_jobs/"
ANSWER = json.loads((Path(__file__).parent / "fixtures" / "workingnomads_jobs.json").read_text(encoding="utf-8"))


def _only_working_nomads(workspace) -> None:
    sources = yaml.safe_load((workspace / "config" / "settings.yaml").read_text(encoding="utf-8"))["search"]["sources"]
    local = {"search": {"sources": {name: False for name in sources} | {"workingnomads": True}}}
    (workspace / "config" / "settings.local.yaml").write_text(yaml.safe_dump(local), encoding="utf-8")


def test_a_run_keeps_only_the_product_roles_from_the_working_nomads_api(workspace):
    _only_working_nomads(workspace)

    jobs, report = discover(read_settings(workspace), http=FakeBoards({API_URL: ANSWER}))

    assert report == {"workingnomads": "ok, 2 roles"}
    assert [(j.source, j.external_id, j.company, j.title, j.location, j.workplace, j.published_at, j.url)
            for j in jobs] == [
        ("workingnomads", "9000002", "Sample Pay", "Senior Product Manager, Payments", "Latin America", "remote",
         "2026-12-02", "https://www.workingnomads.com/job/go/9000002/"),  # kept by its title
        ("workingnomads", "9000004", "Trial Market", "Roadmap Owner, Marketplace", "Europe, Latin America, Canada",
         "remote", "2026-11-30", "https://www.workingnomads.com/job/go/9000004/")]  # kept by its Product category
    pay = jobs[0]
    assert pay.apply_url == pay.url
    assert pay.description.startswith("Sample Pay helps freelancers get paid.") and "<p>" not in pay.description
    assert pay.tags == ["product management", "payments", "fintech"]


def test_working_nomads_is_off_by_default_and_named_in_the_readme():
    root = Path(__file__).parent.parent
    settings = yaml.safe_load((root / "config" / "settings.yaml").read_text(encoding="utf-8"))

    assert settings["search"]["sources"]["workingnomads"] is False
    assert "Working Nomads" in (root / "README.md").read_text(encoding="utf-8")


def test_a_run_with_the_shared_defaults_does_not_read_working_nomads(workspace):
    asked = []

    class Recorder(FakeBoards):
        def get_json(self, url, params=None):
            asked.append(url)
            return super().get_json(url, params)

    discover(read_settings(workspace), http=Recorder({API_URL: ANSWER}))

    assert API_URL not in asked


def test_the_candidate_switches_working_nomads_on_in_preferences(board):
    [sources] = [f for s in board.get("/api/preferences").json()["sections"] for f in s["fields"]
                 if f["key"] == "sources"]
    assert "Working Nomads" in [o["label"] for o in sources["options"]]

    response = board.http.post("/api/preferences", json={"changes": {"search": {"sources": {"workingnomads": True}}}},
                               headers={"Origin": board.server.url.rstrip("/"), "X-Board-Token": board.token()})

    assert response.status_code == 200, response.text
    [sources] = [f for s in board.get("/api/preferences").json()["sections"] for f in s["fields"]
                 if f["key"] == "sources"]
    assert sources["value"]["workingnomads"] is True
