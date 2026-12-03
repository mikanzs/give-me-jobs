"""Public job-board APIs of the main ATS platforms (no auth, documented for public career sites)."""
from __future__ import annotations

import re

from ..models import Job
from ..textutil import html_to_text, parse_date
from .base import HTTP


def greenhouse(http: HTTP, company: str, token: str) -> list[Job]:
    data = http.get_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs", {"content": "true"})
    return [parse_greenhouse(j, company, token) for j in data.get("jobs", [])]


def parse_greenhouse(j: dict, company: str, token: str) -> Job:
    offices = ", ".join(o.get("name", "") for o in j.get("offices") or [])
    loc = (j.get("location") or {}).get("name", "")
    meta = " ".join(f"{m.get('name')}: {m.get('value')}" for m in j.get("metadata") or [] if m.get("value"))
    # the embed form works for every Greenhouse board, even when absolute_url points to a custom careers site
    embed = f"https://boards.greenhouse.io/embed/job_app?for={token}&token={j['id']}"
    return Job(
        source="greenhouse", external_id=f"{token}:{j['id']}", company=company, title=j.get("title", ""),
        url=j.get("absolute_url", ""), apply_url=embed,
        location=" | ".join(x for x in [loc, offices, meta] if x),
        description=html_to_text(j.get("content")),
        published_at=parse_date(j.get("first_published")), ats="greenhouse",
        tags=[d.get("name", "") for d in j.get("departments") or []],
    )


def lever(http: HTTP, company: str, token: str) -> list[Job]:
    data = http.get_json(f"https://api.lever.co/v0/postings/{token}", {"mode": "json"})
    return [parse_lever(j, company) for j in data]


def parse_lever(j: dict, company: str) -> Job:
    cats = j.get("categories") or {}
    locs = cats.get("allLocations") or [cats.get("location", "")]
    lists = "\n".join(f"{l.get('text')}\n{html_to_text(l.get('content'))}" for l in j.get("lists") or [])
    desc = "\n\n".join(x for x in [j.get("descriptionPlain") or html_to_text(j.get("description")), lists,
                                   j.get("additionalPlain") or html_to_text(j.get("additional"))] if x)
    return Job(
        source="lever", external_id=j["id"], company=company, title=j.get("text", ""),
        url=j.get("hostedUrl", ""), apply_url=j.get("applyUrl") or (j.get("hostedUrl", "") + "/apply"),
        location=" | ".join(x for x in [*locs, j.get("country") or ""] if x),
        workplace=(j.get("workplaceType") or "").replace("unspecified", ""),
        # Lever's public API gives no publication date: createdAt (when the posting was created) is the closest one
        description=desc, published_at=parse_date(j.get("createdAt")), ats="lever",
        tags=[cats.get("team", ""), cats.get("department", ""), cats.get("commitment", "")],
    )


def ashby(http: HTTP, company: str, token: str) -> list[Job]:
    data = http.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{token}", {"includeCompensation": "true"})
    return [parse_ashby(j, company) for j in data.get("jobs", []) if j.get("isListed", True)]


def parse_ashby(j: dict, company: str) -> Job:
    sec = [s.get("location", "") for s in j.get("secondaryLocations") or []]
    country = (((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry")) or ""
    workplace = (j.get("workplaceType") or ("Remote" if j.get("isRemote") else "")).lower()
    comp = (j.get("compensation") or {}).get("compensationTierSummary") or ""
    return Job(
        source="ashby", external_id=j["id"], company=company, title=j.get("title", ""),
        url=j.get("jobUrl", ""), apply_url=j.get("applyUrl") or (j.get("jobUrl", "").rstrip("/") + "/application"),
        location=" | ".join(x for x in [j.get("location", ""), *sec, country] if x), workplace=workplace,
        description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml")),
        published_at=parse_date(j.get("publishedAt")), ats="ashby", salary=comp,
        tags=[j.get("department", ""), j.get("team", ""), j.get("employmentType", "")],
    )


def workable(http: HTTP, company: str, token: str) -> list[Job]:
    data = http.get_json(f"https://apply.workable.com/api/v1/widget/accounts/{token}", {"details": "true"})
    out = []
    for j in data.get("jobs", []):
        locs = [", ".join(x for x in [l.get("city"), l.get("country")] if x) for l in j.get("locations") or []]
        out.append(Job(
            source="workable", external_id=j.get("shortcode") or j.get("id", ""), company=company,
            title=j.get("title", ""), url=j.get("url") or j.get("shortlink", ""),
            apply_url=j.get("application_url") or j.get("url", ""),
            location=" | ".join(locs or [j.get("country", "")]),
            workplace="remote" if j.get("telecommuting") else "",
            description=html_to_text(j.get("description")), published_at=parse_date(j.get("published_on")),
            ats="workable", tags=[j.get("department", ""), j.get("employment_type", "")]))
    return out


def smartrecruiters(http: HTTP, company: str, token: str) -> list[Job]:
    data = http.get_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings", {"limit": 100})
    out = []
    for j in data.get("content", []):
        loc = j.get("location") or {}
        detail = {}
        try:
            detail = http.get_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings/{j['id']}")
        except Exception:
            pass
        sections = ((detail.get("jobAd") or {}).get("sections") or {})
        desc = "\n\n".join(html_to_text((sections.get(k) or {}).get("text")) for k in
                           ("companyDescription", "jobDescription", "qualifications", "additionalInformation"))
        url = f"https://jobs.smartrecruiters.com/{token}/{j['id']}"
        out.append(Job(
            source="smartrecruiters", external_id=j["id"], company=company, title=j.get("name", ""), url=url,
            apply_url=detail.get("applyUrl") or url,
            location=", ".join(x for x in [loc.get("city"), loc.get("region"), (loc.get("country") or "").upper()] if x),
            workplace="remote" if loc.get("remote") else "", description=desc,
            published_at=parse_date(j.get("releasedDate")), ats="smartrecruiters"))
    return out



def posting(http: HTTP, url: str, company: str = "", boards: dict | None = None) -> Job | None:
    """One posting read from its hiring system's public API, when `url` is a Greenhouse, Lever or Ashby posting;
    None otherwise or when that system doesn't list it. `boards` keeps the Ashby boards already read (Ashby only
    lists whole boards), so several postings of one board cost one call."""
    m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)/jobs/(\d+)", url)
    if m:
        j = http.get_json(f"https://boards-api.greenhouse.io/v1/boards/{m[1]}/jobs/{m[2]}", {"content": "true"})
        return parse_greenhouse(j, company or m[1].title(), m[1])
    m = re.search(r"jobs\.lever\.co/([\w-]+)/([0-9a-f-]{36})", url)
    if m:
        j = http.get_json(f"https://api.lever.co/v0/postings/{m[1]}/{m[2]}")
        return parse_lever(j, company or m[1].title())
    m = re.search(r"jobs\.ashbyhq\.com/([\w.-]+)/([0-9a-f-]{36})", url)
    if m:
        boards = {} if boards is None else boards
        if m[1] not in boards:
            boards[m[1]] = http.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{m[1]}",
                                         {"includeCompensation": "true"})
        for j in boards[m[1]].get("jobs", []):
            if j.get("id") == m[2]:
                return parse_ashby(j, company or m[1].title())
    return None


ADAPTERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "workable": workable,
            "smartrecruiters": smartrecruiters}
