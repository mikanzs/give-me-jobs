"""Helpers shared by the test modules: sample job files, fake job boards and `gmj` driven in-process."""
import json
from datetime import date, timedelta
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[1]


def jobs_file(folder: Path, *picks: int) -> Path:
    """A `--from-file` job list holding the picked sample jobs (all of them when none are picked), freshly dated."""
    data = json.loads((ROOT / "tests" / "fixtures" / "sample_jobs.json").read_text(encoding="utf-8"))
    chosen = [data[i] for i in picks] if picks else data
    fresh = [dict(job, published_at=(date.today() - timedelta(days=2)).isoformat()) for job in chosen]
    path = folder / "jobs.json"
    path.write_text(json.dumps(fresh), encoding="utf-8")
    return path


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


def watch_only(workspace: Path, companies: list[dict], **preferences) -> None:
    """The workspace watches only these company boards (every job site off), with any further Preferences."""
    from give_me_jobs.sources import remote_boards
    (workspace / "config" / "companies.yaml").write_text(yaml.safe_dump({"companies": companies}), encoding="utf-8")
    local = {"search": {"sources": {name: False for name in remote_boards.BOARDS}}, **preferences}
    (workspace / "config" / "settings.local.yaml").write_text(yaml.safe_dump(local), encoding="utf-8")


def boards_answering(monkeypatch, answers: dict) -> None:
    """Every source check and Run in this test process gets its board answers from `answers`, not the network."""
    from give_me_jobs import sources
    monkeypatch.setattr(sources, "HTTP", lambda: FakeBoards(answers))


def gmj_in_process(*args: str):
    """`gmj` run inside the test process against the workspace (GMJ_HOME): its exit code and printed output."""
    from typer.testing import CliRunner

    from give_me_jobs.cli import app
    return CliRunner().invoke(app, list(args))
