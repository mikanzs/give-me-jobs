"""Remote-job boards with public APIs/feeds. Each maps its 'who can apply' field into Job.location."""
from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta

from ..filters import role
from ..models import Job, detect_ats
from ..textutil import html_to_text, parse_date
from . import ats_boards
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


PRODUCT_CATEGORY = re.compile(r"product(?: management| managers?)?")  # a category naming product management


def _is_product(title: str, categories: list[str]) -> bool:
    """Whether a job site's posting is a Product role: by a category naming product management ("Product", "Product
    Management", never "Product Design" or "Product Marketing"), otherwise by its title."""
    return (any(PRODUCT_CATEGORY.fullmatch(" ".join(c.lower().split())) for c in categories)
            or role.classify_title(title)[0] in ("primary", "secondary"))


JOBSPRESSO_FEED = "https://jobspresso.co/jobs/feed/"  # robots.txt disallows every URL with a query string
DUBLIN_CORE = "{http://purl.org/dc/elements/1.1/}"  # the feed's XML namespaces: the byline,
RSS_CONTENT = "{http://purl.org/rss/1.0/modules/content/}"  # the full description,
WORDPRESS = "{com-wordpress:feed-additions:1}"  # and the post id


def jobspresso(http: HTTP, queries: list[str]) -> list[Job]:
    """Jobspresso's latest postings (all kinds, WP Job Manager RSS), of which only Product roles are kept: by the
    item's job category when it names product management, otherwise by its title. Company and location come from
    the feed's byline."""
    xml = http.get_text(JOBSPRESSO_FEED)
    out = []
    for it in ET.fromstring(xml).iter("item"):
        title = (it.findtext("title") or "").strip()
        categories = [c.text or "" for c in it.findall("category")]
        if not _is_product(title, categories):
            continue
        byline = it.findtext(f"{DUBLIN_CORE}creator") or ""  # "Company<br>⚲&nbsp;Location"
        company, _, location = re.sub(r"<br\s*/?>", "\n", byline).partition("\n")
        link = (it.findtext("link") or "").strip()
        body = it.findtext(f"{RSS_CONTENT}encoded") or it.findtext("description") or ""
        body = re.sub(r"<p>The post .*?appeared first on .*?</p>", "", body, flags=re.S)
        out.append(Job(
            source="jobspresso",
            external_id=(it.findtext(f"{WORDPRESS}post-id") or link.rstrip("/").rsplit("/", 1)[-1]),
            company=html_to_text(company).strip(), title=title, url=link, apply_url=link,
            location=html_to_text(location).replace("⚲", "").strip(), workplace="remote",
            description=html_to_text(body), published_at=parse_date(it.findtext("pubDate")), tags=categories))
    return out


PJA_PAGES = ("https://productjobsanywhere.com/jobs/product-managers/latam/",
             "https://productjobsanywhere.com/jobs/product-managers/worldwide/")  # robots.txt: Allow: /
PJA_CARD = re.compile(r'<div class="relative flex flex-col[^"]*">')
PJA_AGE = {"minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}  # days per unit of a posting's age
PJA_REGIONS = {"NA": "North America"}  # region chips the page abbreviates, in full


class PageNotRecognised(RuntimeError):
    """A job site's page that yields no listings: its layout changed, so the Run can't tell it from an empty page."""


def _posted(words: str) -> str | None:
    """The latest date a posting's age in words allows ("Today", "an hour ago", "4 days ago", "2 weeks ago",
    "1 month ago"), so a Run never drops it as older than it is. Minutes and hours mean today."""
    words = words.strip().lower()
    if words in ("today", "just now", "new"):
        days = 0
    elif words == "yesterday":
        days = 1
    else:
        m = re.match(r"(\d+|an?)\s+(minute|hour|day|week|month|year)s?\s+ago", words)
        if not m:
            return None
        days = (1 if m[1] in ("a", "an") else int(m[1])) * PJA_AGE[m[2]]
    return (date.today() - timedelta(days=days)).isoformat()


def _pja_listings(page: str) -> list[tuple[str, str, dict]]:
    """A region page's listings: each card's markup, its link to the hiring system, and the details it carries."""
    out = []
    for card in PJA_CARD.split(page)[1:]:
        link = re.search(r'<a class="absolute inset-0[^"]*" href="([^"]+)"', card)
        props = re.search(r'data-ph-props="([^"]+)"', card)
        if link and props:
            out.append((card, html.unescape(link[1]), json.loads(html.unescape(props[1]))))
    return out


def _pja_regions(card: str) -> list[str]:
    """Where a card says the role hires from, as its region chips name it ("LATAM", "North America")."""
    chips = [re.sub(r"^[^\w]+", "", html_to_text(r)).strip()
             for r in re.findall(r'<span class="whitespace-nowrap">(.*?)</span>', card)]
    return [PJA_REGIONS.get(c, c) for c in chips if c]


def productjobsanywhere(http: HTTP, queries: list[str]) -> list[Job]:
    """Product Jobs Anywhere's remote PM roles open to LATAM and worldwide: each card links straight to the employer's
    hiring system, with a utm_source tag kept as attribution. A role listed on both pages counts once. Where that
    system is a board the agent reads (Greenhouse, Lever, Ashby), the posting comes from it (see
    `_with_full_posting`). A page with no listing the agent can read fails the source for the Run: its layout may have
    changed, and "0 roles" would hide that."""
    out, seen, boards = [], set(), {}
    for page in PJA_PAGES:
        listings = _pja_listings(http.get_text(page))
        if not listings:
            raise PageNotRecognised(f"page layout not recognised: {page}")
        for card, apply_url, info in listings:
            job_id = str(info.get("job_id") or "")
            if not job_id or job_id in seen:
                continue
            seen.add(job_id)
            age = re.search(r'<span class="text-sm text-gray-400">(.*?)</span>', card)
            regions = _pja_regions(card)
            job = Job(
                source="productjobsanywhere", external_id=job_id, company=info.get("company_name") or "",
                title=info.get("job_title") or "", url=apply_url, apply_url=apply_url,
                location=", ".join(regions), workplace="remote",
                published_at=_posted(age[1]) if age else None, ats=detect_ats(apply_url))
            out.append(_with_full_posting(http, job, boards, regions))
    return out


def _with_full_posting(http: HTTP, job: Job, boards: dict, regions: list[str]) -> Job:
    """The listing, completed from its hiring system's posting when the agent can read it: that posting's description,
    date, location, workplace and pay are the Job's, as on the company's own board, and the listing's region chips
    become tags (they never outweigh what the employer says, e.g. a hybrid role in New York listed under LATAM). The
    listing alone when it can't be read (an unsupported system, a closed posting or an error): its region chips are
    the location, and the role counts as remote."""
    try:
        full = ats_boards.posting(http, job.apply_url, job.company, boards)
    except Exception:
        full = None
    if full:
        job.description = full.description
        job.published_at = full.published_at or job.published_at
        job.tags = [*full.tags, *regions]
        job.location, job.workplace, job.salary = full.location, full.workplace, full.salary
    return job


WORKING_NOMADS_API = "https://www.workingnomads.com/api/exposed_jobs/"  # free, linked in the site footer; robots allow all


def workingnomads(http: HTTP, queries: list[str]) -> list[Job]:
    """Working Nomads' latest postings (all kinds, its free API), of which only Product roles are kept: by the
    posting's category when it names product management, otherwise by its title."""
    out = []
    for j in http.get_json(WORKING_NOMADS_API) or []:
        title = (j.get("title") or "").strip()
        if not _is_product(title, [j.get("category_name") or ""]):
            continue
        url = j.get("url") or ""
        out.append(Job(
            source="workingnomads", external_id=url.rstrip("/").rsplit("/", 1)[-1], company=j.get("company_name") or "",
            title=title, url=url, apply_url=url, location=j.get("location") or "", workplace="remote",
            description=html_to_text(j.get("description")), published_at=parse_date(j.get("pub_date")),
            tags=[t.strip() for t in (j.get("tags") or "").split(",") if t.strip()]))
    return out


BOARDS = {"remotive": remotive, "remoteok": remoteok, "himalayas": himalayas, "jobicy": jobicy,
          "getonbrd": getonbrd, "jobspresso": jobspresso,
          "productjobsanywhere": productjobsanywhere, "workingnomads": workingnomads}
