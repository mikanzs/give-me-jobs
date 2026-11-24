"""Read-only IMAP monitor: confirms submissions, detects rejections/interviews/assessments, and turns your own
LinkedIn job-alert emails into leads. It never sends, deletes, moves or marks mail."""
from __future__ import annotations

import email
import imaplib
import os
import re
from datetime import date, timedelta
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime

from ..textutil import fold, html_to_text, normalize_company

RULES = [  # order = precedence when several match
    ("offer", r"\b(offer letter|pleased to offer|job offer|proposta de trabalho|oferta)\b"),
    ("interview", r"\b(interview|schedule (a|some) time|availability for a (call|chat)|next steps?|calendly|goodtime|"
                  r"meet the team|phone screen|bate[- ]papo|entrevista)\b"),
    ("assessment", r"\b(assessment|take[- ]home|case study|coding challenge|exercise|desafio|teste t[ée]cnico)\b"),
    ("rejection", r"\b(unfortunately|not (be )?moving forward|move forward with other|decided to (pursue|proceed with) other|"
                  r"will not be (progressing|proceeding)|position has been filled|no longer considering|infelizmente|"
                  r"n[aã]o (seguiremos|avan[cç]aremos))\b"),
    ("info_request", r"\b(additional information|please (provide|complete|send)|missing information|complete your application)\b"),
    ("confirmation", r"\b(thank you for (applying|your application|your interest)|application (was |has been )?(received|submitted)|"
                     r"we('ve| have) received your application|obrigad[oa] por se candidatar|recebemos sua candidatura)\b"),
]
STATUS_FOR = {"offer": "Offer", "interview": "Interview", "assessment": "Assessment", "rejection": "Rejected",
              "info_request": "Info Requested", "confirmation": "Applied"}
ATS_SENDERS = ("greenhouse", "lever.co", "ashbyhq", "workday", "smartrecruiters", "workable", "icims", "gupy", "recruitee", "teamtailor")


def classify(subject: str, body: str) -> str | None:
    text = fold(subject + "\n" + body[:6000])
    for label, pat in RULES:
        if re.search(pat, text):
            return label
    return None


def _decode(s) -> str:
    try:
        return str(make_header(decode_header(s or "")))
    except Exception:
        return s or ""


def _body(msg) -> str:
    parts = []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        ctype = part.get_content_type()
        if ctype in ("text/plain", "text/html") and not part.get_filename():
            try:
                payload = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
            except Exception:
                continue
            parts.append(html_to_text(payload) if ctype == "text/html" else payload)
    return "\n".join(parts)


def match_application(apps, sender: str, subject: str, body: str):
    dom = sender.split("@")[-1].lower()
    text = fold(subject + " " + body[:4000])
    best = None
    for a in apps:
        key = normalize_company(a["company"])
        if not key:
            continue
        if key in re.sub(r"[^a-z0-9]", "", dom) or re.search(rf"\b{re.escape(fold(a['company']))}\b", text):
            if best is None or (a["application_date"] or "") > (best["application_date"] or ""):
                best = a
    return best


def linkedin_leads(body: str) -> list[str]:
    ids = set(re.findall(r"linkedin\.com/(?:comm/)?jobs/view/(\d+)", body))
    return [f"https://www.linkedin.com/jobs/view/{i}/" for i in sorted(ids)]


def run(settings, tracker, llm=None) -> dict:
    if not settings.get("monitor.email_enabled"):
        return {"skipped": "monitor.email_enabled is false"}
    user, pwd = os.environ.get("IMAP_USER"), os.environ.get("IMAP_PASSWORD")
    if not (user and pwd):
        return {"skipped": "IMAP_USER / IMAP_PASSWORD missing in .env"}
    since = (date.today() - timedelta(days=int(settings.get("monitor.lookback_days", 14)))).strftime("%d-%b-%Y")
    stats = {"scanned": 0, "updates": [], "leads": []}
    apps = tracker.applications()
    M = imaplib.IMAP4_SSL(settings.get("monitor.imap_host", "imap.gmail.com"))
    try:
        M.login(user, pwd)
        M.select("INBOX", readonly=True)  # read-only: nothing is flagged as read
        typ, data = M.search(None, f'(SINCE "{since}")')
        for num in (data[0].split() if data and data[0] else [])[-500:]:
            typ, msg_data = M.fetch(num, "(BODY.PEEK[])")
            if not msg_data or not msg_data[0]:
                continue
            msg = email.message_from_bytes(msg_data[0][1])
            mid = msg.get("Message-ID") or f"{num.decode()}-{msg.get('Date')}"
            if tracker.email_seen(mid):
                continue
            stats["scanned"] += 1
            sender = parseaddr(msg.get("From", ""))[1].lower()
            subject = _decode(msg.get("Subject"))
            body = _body(msg)
            try:
                received = parsedate_to_datetime(msg.get("Date")).date().isoformat()
            except Exception:
                received = date.today().isoformat()
            if "jobalerts" in sender or ("linkedin" in sender and "job" in subject.lower()):
                if settings.get("search.sources.linkedin_alert_emails", True):
                    stats["leads"] += linkedin_leads(body)
                tracker.save_email(mid, received, sender, subject, "linkedin_alert", None)
                continue
            label = classify(subject, body)
            if not label:
                tracker.save_email(mid, received, sender, subject, "unrelated", None)
                continue
            app = match_application(apps, sender, subject, body)
            if app is None and any(s in sender for s in ATS_SENDERS):
                stats["updates"].append(f"UNMATCHED recruiting email ({label}): {subject[:90]} — check manually")
            tracker.save_email(mid, received, sender, subject, label, app["job_uid"] if app else None)
            if app:
                if label == "confirmation" and app["submission_status"] != "Submitted":
                    tracker.record_application(app["job_uid"], submission_status="Submitted",
                                               confirmation_evidence=f"email {received}: {subject[:120]}")
                new_status = STATUS_FOR[label]
                if new_status != app["current_status"] and not (label == "confirmation" and app["current_status"] not in (None, "", "Applied")):
                    tracker.set_status(app["job_uid"], new_status, f"email {received}: {subject[:100]}")
                    stats["updates"].append(f"{app['company']} — {app['title']}: {new_status} ({subject[:70]})")
    finally:
        try:
            M.logout()
        except Exception:
            pass
    stats["leads"] = sorted(set(stats["leads"]))
    return stats
