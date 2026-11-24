"""Is the posting still open? Checked before applying and periodically for tracked jobs."""
from __future__ import annotations

import re

from ..sources.base import HTTP
from ..textutil import now_iso

CLOSED = re.compile(r"(no longer (accepting|available|open)|job (is )?(closed|expired|not found)|position (has been )?filled|"
                    r"this (job|position|posting) (has been|is) (closed|removed)|vaga (encerrada|fechada|expirada)|page not found)", re.I)


def check(job, http: HTTP | None = None) -> tuple[bool, str]:
    http = http or HTTP(polite_delay=0.2)
    url = job["url"] or job["apply_url"]
    if job["source"] == "greenhouse" and ":" in job["external_id"]:
        token, jid = job["external_id"].split(":", 1)
        url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs/{jid}"
    elif job["source"] == "lever" and "lever.co/" in (job["url"] or ""):
        m = re.search(r"jobs\.lever\.co/([\w-]+)/([0-9a-f-]{36})", job["url"])
        if m:
            url = f"https://api.lever.co/v0/postings/{m[1]}/{m[2]}"
    code, text = http.status(url)
    if code in (404, 410):
        return False, f"HTTP {code}"
    if code == 0:
        return True, f"unreachable ({text[:60]}) — assumed open"
    if code == 200 and CLOSED.search(text[:50000]):
        return False, "page says the job is closed"
    return True, f"HTTP {code}"


def refresh(tracker, jobs, http: HTTP | None = None) -> list[str]:
    closed = []
    for j in jobs:
        ok, why = check(j, http)
        tracker.update_job(j["uid"], is_active=1 if ok else 0, active_checked_at=now_iso())
        if not ok:
            tracker.event(j["uid"], "closed", why)
            if j["stage"] not in ("applied",):
                tracker.update_job(j["uid"], stage="closed")
            closed.append(f"{j['company']} — {j['title']} ({why})")
    tracker.commit()
    return closed
