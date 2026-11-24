"""Helpers shared by the test modules: sample job files, fake job boards, fake executables, and `gmj` driven
in-process or run as a real program."""
import json
import os
import platform
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[1]


def fake_executable(folder: Path, name: str, script: Path, *args, shell: str | None = None) -> None:
    """Put a `name` command in `folder` that runs the Python `script` with `args`, then its own arguments.

    It is a .cmd launcher for Windows (cmd, PowerShell, Python's subprocess), or a /bin/sh script elsewhere and
    for a POSIX shell on Windows (`shell="sh"`)."""
    words = [sys.executable, script, *args]
    if (shell or ("cmd" if os.name == "nt" else "sh")) == "cmd":
        command = " ".join(f'"{w}"' for w in words)
        (folder / f"{name}.cmd").write_text(f"@echo off\r\n{command} %*\r\n", encoding="utf-8")
    else:
        command = " ".join(f'"{Path(w).as_posix()}"' for w in words)
        (folder / name).write_text(f'#!/bin/sh\nexec {command} "$@"\n', encoding="utf-8", newline="\n")
        (folder / name).chmod(0o755)


def gmj(*args: str, system: str | None = None, stdin: str = "", env: dict | None = None, **redirect):
    """`gmj` run as a real program against the workspace (GMJ_HOME), with `env` on top of this process's.

    With `system`, the program behaves as if this machine ran that system. Its output is captured as UTF-8 text,
    unless `stdout`/`stderr` are given: then they receive the raw bytes."""
    if system and system != platform.system():
        launcher = ["-c", f"import platform; platform.system = lambda: {system!r}; "
                          "from give_me_jobs.cli import main; main()"]
    else:
        launcher = ["-m", "give_me_jobs.cli"]
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8", **(env or {})}
    run = dict(cwd=os.environ.get("GMJ_HOME"), env=environment, timeout=180)
    if redirect:
        return subprocess.run([sys.executable, *launcher, *args], **run, **redirect)
    return subprocess.run([sys.executable, *launcher, *args], **run, input=stdin, capture_output=True, text=True,
                          encoding="utf-8")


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
