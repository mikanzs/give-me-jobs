"""Remote-job boards with public APIs/feeds. Each maps its 'who can apply' field into Job.location."""
from __future__ import annotations

import xml.etree.ElementTree as ET

from ..models import Job, detect_ats
from ..textutil import html_to_text, parse_date
from .base import HTTP


def remotive(http: HTTP, queries: list[str]) -> list[Job]:
    # Remotive asks API users to keep requests low (a few per day) and to link back to the listing.
    data = http.get_json("https://remotive.com/api/remote-jobs", {"category": "product"})
    out = []
    for j in data.get("jobs", []):
        out.append(Job(
            source="remotive", external_id=str(j["id"]), company=j.get("company_name", ""), title=j.get("title", ""),
            url=j.get("url", ""), apply_url=j.get("url", ""), location=j.get("candidate_required_location", ""),
            workplace="remote", description=html_to_text(j.get("description")),
            published_at=parse_date(j.get("publication_date")), tags=j.get("tags") or [], salary=j.get("salary", "")))
    return out


def remoteok(http: HTTP, queries: list[str]) -> list[Job]:
    data = http.get_json("https://remoteok.com/api", {"tag": "product"})
    out = []
    for j in data:
        if not isinstance(j, dict) or "id" not in j:
            continue  # first element is the legal notice
        apply = j.get("apply_url") or j.get("url", "")
        out.append(Job(
            source="remoteok", external_id=str(j["id"]), company=j.get("company", ""), title=j.get("position", ""),
            url=j.get("url", ""), apply_url=apply, location=j.get("location", ""), workplace="remote",
            description=html_to_text(j.get("description")), published_at=parse_date(j.get("date") or j.get("epoch")),
            ats=detect_ats(apply), tags=j.get("tags") or [],
            salary=f"{j.get('salary_min')}-{j.get('salary_max')}" if j.get("salary_min") else ""))
    return out


def himalayas(http: HTTP, queries: list[str]) -> list[Job]:
    out, seen = [], set()
    for q in queries[:3]:
        try:
            data = http.get_json("https://himalayas.app/jobs/api/search", {"q": q, "country": "Brazil"})
        except Exception:
            data = http.get_json("https://himalayas.app/jobs/api", {"limit": 50})
        for j in data.get("jobs", []):
            gid = j.get("guid") or j.get("applicationLink")
            if gid in seen:
                continue
            seen.add(gid)
            restr = j.get("locationRestrictions") or []
            loc = ", ".join(r if isinstance(r, str) else r.get("name", "") for r in restr) or "Worldwide"
            tz = j.get("timezoneRestrictions") or []
            apply = j.get("applicationLink", "")
            out.append(Job(
                source="himalayas", external_id=str(gid), company=j.get("companyName", ""), title=j.get("title", ""),
                url=apply, apply_url=apply, location=loc + (f" | timezones: {tz}" if tz else ""), workplace="remote",
                description=html_to_text(j.get("description") or j.get("excerpt")), published_at=parse_date(j.get("pubDate")),
                ats=detect_ats(apply), tags=j.get("categories") or []))
    return out


def jobicy(http: HTTP, queries: list[str]) -> list[Job]:
    out = []
    for geo in ("latam", "brazil"):
        try:
            data = http.get_json("https://jobicy.com/api/v2/remote-jobs", {"count": 50, "geo": geo, "tag": "product manager"})
        except Exception:
            continue
        for j in data.get("jobs", []):
            out.append(Job(
                source="jobicy", external_id=str(j["id"]), company=j.get("companyName", ""), title=j.get("jobTitle", ""),
                url=j.get("url", ""), apply_url=j.get("url", ""), location=j.get("jobGeo", geo), workplace="remote",
                description=html_to_text(j.get("jobDescription") or j.get("jobExcerpt")),
                published_at=parse_date(j.get("pubDate")), tags=j.get("jobIndustry") or []))
    return out


def getonbrd(http: HTTP, queries: list[str]) -> list[Job]:
    out = []
    for q in queries[:3]:
        data = http.get_json("https://www.getonbrd.com/api/v0/search/jobs", {"query": q, "per_page": 50, "expand": '["company"]'})
        for item in data.get("data", []):
            a = item.get("attributes", {})
            comp = (((a.get("company") or {}).get("data") or {}).get("attributes") or {}).get("name", "")
            countries = a.get("countries") or []
            remote = a.get("remote") or a.get("remote_modality") in ("fully_remote", "remote_local")
            loc = ", ".join(countries) if countries else ("Remote (LATAM)" if remote else "")
            if a.get("remote_modality") == "fully_remote" and a.get("remote_zone"):
                loc = f"{loc} | zone: {a.get('remote_zone')}"
            url = (item.get("links") or {}).get("public_url", "")
            out.append(Job(
                source="getonbrd", external_id=str(item.get("id")), company=comp, title=a.get("title", ""), url=url,
                apply_url=url, location=loc, workplace="remote" if remote else (a.get("remote_modality") or ""),
                description="\n\n".join(html_to_text(a.get(k)) for k in ("description", "functions", "desirable", "benefits") if a.get(k)),
                published_at=parse_date(a.get("published_at"))))
    return out


def weworkremotely(http: HTTP, queries: list[str]) -> list[Job]:
    xml = http.get_text("https://weworkremotely.com/categories/remote-product-jobs.rss")
    out = []
    for it in ET.fromstring(xml).iter("item"):
        title = it.findtext("title") or ""
        company, _, role = title.partition(":")
        link = it.findtext("link") or ""
        out.append(Job(
            source="weworkremotely", external_id=link.rsplit("/", 1)[-1], company=company.strip(),
            title=(role or title).strip(), url=link, apply_url=link, location=it.findtext("region") or "",
            workplace="remote", description=html_to_text(it.findtext("description")),
            published_at=parse_date(it.findtext("pubDate"))))
    return out


BOARDS = {"remotive": remotive, "remoteok": remoteok, "himalayas": himalayas, "jobicy": jobicy,
          "getonbrd": getonbrd, "weworkremotely": weworkremotely}
