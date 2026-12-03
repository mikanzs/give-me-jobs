"""Discovery orchestration."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import httpx

from ..models import Job, detect_ats
from ..textutil import html_to_text
from . import ats_boards, remote_boards
from .base import HTTP

log = logging.getLogger("gmj.sources")
BOARD_NOT_FOUND = "board not found (check the ats and token in config/companies.yaml)"
# Systems that answer an unknown board exactly like an empty one, so "0 open roles" may also mean a wrong token
EMPTY_OR_UNKNOWN = {"smartrecruiters": "SmartRecruiters can't tell an unknown board from an empty one"}


def _open_roles(jobs: list[Job], ats: str | None = None) -> str:
    """The source check's words for a source that answered: open with N roles, or open but empty right now."""
    if jobs:
        return f"ok, {len(jobs)} role{'s' if len(jobs) > 1 else ''}"
    caveat = EMPTY_OR_UNKNOWN.get(ats)
    return f"ok, 0 open roles ({caveat})" if caveat else "ok, 0 open roles"


def _error(e: Exception) -> str:
    """The source check's words for a source that failed; one broken source never stops the Run."""
    return f"error: {type(e).__name__}: {str(e)[:120]}"


def discover(settings, http: HTTP | None = None) -> tuple[list[Job], dict]:
    http = http or HTTP()
    enabled = settings.get("search.sources", {}) or {}
    queries = settings.get("search.queries", []) or []
    jobs: list[Job] = []
    report: dict[str, str] = {}
    if enabled.get("company_boards", True):
        for c in settings.companies:
            fn = ats_boards.ADAPTERS.get(c.get("ats"))
            key = f"{c.get('ats')}:{c.get('token')}"
            if not fn:
                report[key] = "unsupported ats"
                continue
            try:
                found = fn(http, c["name"], c["token"])
                jobs += found
                report[key] = _open_roles(found, c.get("ats"))
            except httpx.HTTPStatusError as e:
                report[key] = BOARD_NOT_FOUND if e.response.status_code == 404 else _error(e)
            except Exception as e:
                report[key] = _error(e)
    for name, fn in remote_boards.BOARDS.items():
        if not enabled.get(name, False):
            continue
        try:
            found = fn(http, queries)
            jobs += found
            report[name] = _open_roles(found)
        except Exception as e:
            report[name] = _error(e)
    return jobs, report


def load_fixture(path: Path) -> list[Job]:
    """Offline mode: a JSON list of Job dicts (used by tests and `gmj discover --from-file`)."""
    return [Job(**{k: v for k, v in d.items() if k in Job.__dataclass_fields__}) for d in json.loads(path.read_text(encoding="utf-8"))]


def job_from_url(url: str, http: HTTP | None = None, company: str = "", jd_text: str = "") -> Job:
    """Manual intake for any posting (LinkedIn, Wellfound, Workday, Gupy...). Uses the ATS API when the URL allows."""
    http = http or HTTP()
    ats = detect_ats(url)
    m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)/jobs/(\d+)", url)
    if m:
        j = http.get_json(f"https://boards-api.greenhouse.io/v1/boards/{m[1]}/jobs/{m[2]}", {"content": "true"})
        return ats_boards.parse_greenhouse(j, company or m[1].title(), m[1])
    m = re.search(r"jobs\.lever\.co/([\w-]+)/([0-9a-f-]{36})", url)
    if m:
        j = http.get_json(f"https://api.lever.co/v0/postings/{m[1]}/{m[2]}")
        return ats_boards.parse_lever(j, company or m[1].title())
    m = re.search(r"jobs\.ashbyhq\.com/([\w.-]+)/([0-9a-f-]{36})", url)
    if m:
        data = http.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{m[1]}")
        for j in data.get("jobs", []):
            if j.get("id") == m[2]:
                return ats_boards.parse_ashby(j, company or m[1].title())
    text = jd_text
    title = ""
    if not text:
        try:
            page = http.get_text(url)
            tm = re.search(r"<title>(.*?)</title>", page, re.S | re.I)
            title = html_to_text(tm[1]) if tm else ""
            text = html_to_text(page)
        except Exception as e:
            raise RuntimeError(f"Could not fetch {url} ({e}). Save the job description to a .txt file and pass --jd-file.")
    return Job(source="manual", external_id=re.sub(r"\W+", "", url)[-40:], company=company or "Unknown",
               title=title[:120] or "Unknown title", url=url, apply_url=url, description=text[:60000],
               ats=ats)  # no posting date: the page gives none, and today's would be invented
