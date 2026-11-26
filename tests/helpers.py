"""Helpers shared by the test modules: sample job files, fake job boards, fake executables, and `gmj` driven
in-process or run as a real program."""
import json
import os
import platform
import socket
import subprocess
import sys
import threading
from contextlib import contextmanager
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


def _dead_loopback_port() -> int:
    """A loopback port nothing listens on (it was free a moment ago), so a connection there is refused at once."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


_DEAD_PROXY = f"http://127.0.0.1:{_dead_loopback_port()}"
_PROXY_VARIABLES = ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"]
_PROXY_VARIABLES += [] if os.name == "nt" else [v.lower() for v in _PROXY_VARIABLES]  # Windows: case-insensitive
NO_NETWORK = {**{v: _DEAD_PROXY for v in _PROXY_VARIABLES}, "NO_PROXY": "localhost,127.0.0.1,::1",
              **({} if os.name == "nt" else {"no_proxy": "localhost,127.0.0.1,::1"})}
"""Environment for a program a test starts: the audit hook can't see into it, so every request it makes goes to a
proxy where nothing listens, and fails at once. Loopback addresses bypass the proxy and stay reachable."""


def offline(env: dict) -> dict:
    return {**env, **NO_NETWORK}


def gmj(*args: str, system: str | None = None, stdin: str = "", env: dict | None = None, **redirect):
    """`gmj` run as a real program against the workspace (GMJ_HOME), with `env` on top of this process's, and no
    way to reach the network (see `NO_NETWORK`).

    With `system`, the program behaves as if this machine ran that system. Its output is captured as UTF-8 text,
    unless `stdout`/`stderr` are given: then they receive the raw bytes."""
    if system and system != platform.system():
        launcher = ["-c", f"import platform; platform.system = lambda: {system!r}; "
                          "from give_me_jobs.cli import main; main()"]
    else:
        launcher = ["-m", "give_me_jobs.cli"]
    environment = offline({**os.environ, "PYTHONIOENCODING": "utf-8", **(env or {})})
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


# ------------------------------------------------- scoring tests: tracked Jobs, the fake AI and its payloads
def job_of(app, company: str):
    """The tracked Job of this company (its tracker row)."""
    return next(r for r in app.tracker.jobs(where="company=?", params=(company,)))


class FakeAI:
    """An AI that is available (or not) and answers every request with the same payload, or with the next of a list
    of payloads. It keeps what it was sent, and counts what it was asked."""
    unavailable_reason = None

    def __init__(self, payload=None, available: bool = True):
        self.payload, self.available, self.sent = {} if payload is None else payload, available, []

    def complete_json(self, system, user, **kw):
        self.sent.append(f"{system}\n{user}")
        return self.payload.pop(0) if isinstance(self.payload, list) else self.payload

    def complete(self, system, user, **kw):
        self.sent.append(f"{system}\n{user}")
        return "ok"

    @property
    def asked(self) -> dict[str, int]:
        """How many requirement extractions and requirement ratings it was asked for, and how many other requests."""
        from give_me_jobs import ats_match
        kinds = ["extract" if s.startswith(ats_match.EXTRACT_SYSTEM) else "rate" if s.startswith(ats_match.RATE_SYSTEM)
                 else "other" for s in self.sent]
        return {kind: kinds.count(kind) for kind in ("extract", "rate", "other")}


FIT_PAYLOAD = {  # the AI's Fit score payload, for tests that look at the ATS match
    "scores": {"pm_responsibilities": 22, "experience_seniority": 18, "technical_domain": 16, "ai_data_software": 12,
               "company_strategy": 8, "language_collaboration": 9},
    "top_reasons": [], "risks": [], "unmet_mandatory": [], "remote_eligibility": "unclear", "eligibility_quote": "",
}


def ats_ai(requirements: list[dict], rated: list[dict]) -> FakeAI:
    """The fake AI answering with the Fit scores, the posting's requirements and how a CV meets them."""
    return FakeAI({**FIT_PAYLOAD, "requirements": requirements, "ratings": rated})


ACME_REQUIREMENTS = [  # Acme AI's posting: four Must-haves and three Nice-to-haves, quoted verbatim
    {"kind": "must_have", "skill": "B2B", "quote": "5+ years of product management experience in B2B SaaS or fintech"},
    {"kind": "must_have", "skill": "AI Agents",
     "quote": "Hands-on experience shipping LLM, AI agents or generative AI features"},
    {"kind": "must_have", "skill": "Event-driven Architecture", "quote": "event-driven architecture"},
    {"kind": "must_have", "skill": "Cloud", "quote": "cloud (AWS)"},
    {"kind": "nice_to_have", "skill": "Payments", "quote": "Experience with capital markets or payments."},
    {"kind": "nice_to_have", "skill": "Startup", "quote": "Startup experience (Series B)."},
    {"kind": "nice_to_have", "skill": "Portuguese", "quote": "Portuguese or Spanish is a plus"},
]


def ratings(*rows) -> list[dict]:
    """Ratings as the AI gives them: (skill, rating, cited reference, ...) per requirement."""
    return [{"skill": skill, "rating": rating, "references": list(ids)} for skill, rating, *ids in rows]


ACME_RATINGS = ratings(  # 3 Must-haves met and 1 partly met; 1 Nice-to-have met, 1 not met, 1 unknown
    ("B2B", "met", "arp_spm_4", "arp_pm_1"), ("AI Agents", "met", "arp_spm_1"),
    ("Event-driven Architecture", "met", "arp_spm_5"), ("Cloud", "partly_met", "arp_pm_1"),
    ("Payments", "met", "arp_spm_4"), ("Startup", "not_met"), ("Portuguese", "unknown"))
ACME_MUSTS = ["B2B", "AI Agents", "Event-driven Architecture", "Cloud"]
ACME_NICES = ["Payments", "Startup", "Portuguese"]


def met(musts: int, nices: int, partly: str = "not_met") -> list[dict]:
    """Ratings of Acme AI's requirements meeting the first `musts` Must-haves and `nices` Nice-to-haves; the rest
    rated `partly`."""
    rows = [(s, "met" if i < musts else partly, "arp_spm_3") for i, s in enumerate(ACME_MUSTS)]
    rows += [(s, "met" if i < nices else partly, "arp_spm_3") for i, s in enumerate(ACME_NICES)]
    return ratings(*rows)


def evaluated(app, company: str, requirements: list[dict], rated: list[dict]) -> str:
    """One tracked Job evaluated again with the fake AI answering these requirements and ratings; its uid."""
    uid = job_of(app, company)["uid"]
    app.llm = ats_ai(requirements, rated)
    app.evaluate([uid], force=True)
    return uid


def estimate(app, company: str, requirements: list[dict], rated: list[dict]) -> dict:
    """One tracked Job evaluated again with the fake AI; its stored ATS match."""
    from give_me_jobs.ats_match import ats_of
    return ats_of(app.tracker.job(evaluated(app, company, requirements, rated)))


def report_entry(report: str, company: str) -> list[str]:
    """A best Job's lines in the daily report: its headline line and the indented lines under it."""
    best = report.split("- Best opportunities:")[1].split("\n\n")[0].splitlines()
    start = next(i for i, line in enumerate(best) if f"[{company} — " in line)
    end = next((i for i in range(start + 1, len(best)) if best[i].startswith("  - ")), len(best))
    return best[start:end]


# ------------------------------------------------- scoring tests: the example candidate's files, changed
def reloaded(workspace: Path):
    """The agent as the next Run starts it, reading the workspace's files again."""
    from give_me_jobs.config import load_settings
    from give_me_jobs.pipeline import App
    return App(load_settings(workspace))


def edit_fact_bank(workspace: Path, old: str, new: str):
    """The example candidate's Fact bank with one wording changed; the agent as the next Run starts it."""
    path = workspace / "profile" / "master_profile.yaml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")
    return reloaded(workspace)


GENERATIVE = ("Built Claude-based AI agents that pre-screen", "Built Claude-based generative AI agents that pre-screen")


def answering(workspace: Path, section: str = "work_eligibility", **answers):
    """The example candidate's Application answers with these answers given in one section; the agent as the next
    Run starts it."""
    path = workspace / "profile" / "application_answers.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data[section] = {**(data.get(section) or {}), **answers}
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return reloaded(workspace)


def remembered(workspace: Path) -> dict[str, str]:
    """The answers to specific questions among the Application answers, as the Preferences page shows them."""
    from give_me_jobs import preferences
    from give_me_jobs.config import read_settings
    [field] = [f for section in preferences.view(read_settings(workspace))["sections"] for f in section["fields"]
               if f["key"] == "approved_answers"]
    return {row["question"]: row["answer"] for row in field["value"]}


def cv_at(workspace: Path, name: str):
    """The agent, with its master CV at profile/<name>."""
    (workspace / "config" / "settings.local.yaml").write_text(f"paths:\n  master_cv: profile/{name}\n",
                                                              encoding="utf-8")
    return reloaded(workspace)


def oversized_cv(workspace: Path) -> Path:
    """profile/big_cv.pdf: the example candidate's master CV, padded to 3.1 MB (over most systems' size limit)."""
    pdf = (workspace / "profile" / "master_cv.pdf").read_bytes()
    big = workspace / "profile" / "big_cv.pdf"
    big.write_bytes(pdf + b"\n%" + b"0" * (3 * 1024 * 1024) + b"\n")
    return big


PAYMENTS_PM = """We are building the payments infrastructure for Latin America.
Responsibilities
- Own the roadmap for our settlement and payouts platform (APIs, webhooks).
- Lead discovery with B2B customers and prioritize the backlog with engineering.
- Define KPIs and drive go-to-market with sales.
Requirements
- 4+ years as a Product Manager in fintech, payments or financial infrastructure.
- Experience with regulated products and compliance (Central Bank).
- Comfortable with SQL and data-driven decisions.
- Fluent English and Portuguese."""


def ipe_job(description: str, title: str = "Product Manager, Payments", location: str = "Curitiba, Brazil",
            workplace: str = "remote"):
    """A remote Job at Ipê Pagamentos, hiring in Brazil, with this posting."""
    import hashlib
    from give_me_jobs.models import Job
    return Job(source="greenhouse", external_id=hashlib.sha1(f"{title}\n{description}".encode()).hexdigest()[:12],
               company="Ipê Pagamentos", title=title, url="https://boards.example.com/ipe/1", description=description,
               location=location, workplace=workplace, published_at=date.today().isoformat())


def posted(app, description: str, **job) -> dict:
    """Track and evaluate one Ipê Pagamentos Job with this posting (see `ipe_job`); its stored ATS match."""
    from give_me_jobs.ats_match import ats_of
    j = ipe_job(description, **job)
    app.ingest([j])
    app.evaluate([j.uid])
    return ats_of(app.tracker.job(j.uid))


# ------------------------------------------------- the board, driven the way its page drives it
class BoardClient:
    """Talks to a board served in-process on the loopback address, the way its page does: from the page's own
    origin, with the page's token on every state-changing call."""

    def __init__(self, server):
        self.server = server
        self.http = httpx.Client(base_url=server.url, trust_env=False, timeout=10)

    def get(self, path: str, **kw) -> httpx.Response:
        return self.http.get(path, **kw)

    def board(self) -> dict:
        response = self.get("/api/board")
        assert response.status_code == 200, response.text
        return response.json()

    def columns(self) -> dict[str, list[dict]]:
        """Each column's cards, by the column's name as the Candidate reads it."""
        return {c["name"]: c["cards"] for c in self.board()["columns"]}

    def card(self, company: str) -> tuple[str, dict]:
        """The column a company's Job is in, and its card; "hidden" when it sits behind the toggle."""
        board = self.board()
        places = [(c["name"], card) for c in board["columns"] for card in c["cards"]]
        places += [("hidden", card) for card in board["hidden"]["cards"]]
        found = [(column, card) for column, card in places if card["company"] == company]
        assert len(found) == 1, f"{company}: {found}"
        return found[0]

    def later(self, **delta) -> None:
        """The board reads the time as this much later than now (timedelta arguments)."""
        from datetime import datetime, timedelta
        self.server.clock = lambda: datetime.now() + timedelta(**delta)

    def close(self) -> None:
        self.http.close()


@contextmanager
def serving(workspace: Path, ports: tuple[int, ...] = (0,)):
    """The workspace's board, served in-process on the loopback address (any free port by default) until the block
    ends; a client driving it as its page does. No browser is opened."""
    from give_me_jobs.board import server
    from give_me_jobs.config import load_settings
    served = server.start(load_settings(workspace), ports=list(ports))
    threading.Thread(target=served.serve_forever, daemon=True).start()
    client = BoardClient(served)
    try:
        yield client
    finally:
        client.close()
        served.shutdown()
        served.server_close()
