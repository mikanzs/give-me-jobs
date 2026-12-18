"""Daily Run reports (project section 12) and the weekly review. Only real tracker data is reported."""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from .ats_match import ats_of, headline as ats_headline, is_rough
from . import wording
from .ats_models import summary as system_summary
from .checks import readability_label, summary_line as checks_line
from .cv.ats import decision_words
from .explanation import BANDS, fit_of
from .textutil import today


def _link(r) -> str:
    return f"[{r['company']} — {r['title']}]({r['url']})"


REPORT_TOP = 2  # strengths and lacking items per best Job in the daily report


APPLICATION_WORDS = {"Submitted": "Submitted", "Pending": "Unconfirmed", "Failed": "Application failed"}


def _where(tracker, r) -> str:
    """Where a Job stands, in the glossary's words: its stage, or its Application's status once it has one."""
    if r["stage"] == "applied":
        application = next(iter(tracker.applications("a.job_uid=?", (r["uid"],))), None)
        if application is not None and application["submission_status"] in APPLICATION_WORDS:
            return APPLICATION_WORDS[application["submission_status"]]
    return wording.stage(r["stage"])


def _best_job(tracker, r, fit: dict | None) -> list[str]:
    """One best Job: its Fit score and band, then its top strengths and lacking items."""
    score = f"{fit['total']} {BANDS[fit['band']]}" if fit else str(r["fit_score"])
    lines = [f"  - {score} · {_link(r)} · {wording.eligibility(r['eligibility'])} · {_where(tracker, r)}"]
    if fit and fit["strengths"]:
        lines.append("    - Strengths: " + "; ".join(s["text"] for s in fit["strengths"][:REPORT_TOP]))
    if fit and fit["lacking"]:
        lines.append("    - Lacking: " + "; ".join(x["text"] for x in fit["lacking"][:REPORT_TOP]))
    return lines


def _ats_line(ats: dict | None) -> list[str]:
    """A best Job's ATS match, labelled as the estimate it is (kept apart from its Fit score), with its value
    before → after tailoring once a Tailored CV has been matched, the employer's system, then its separate checks."""
    if not ats:
        return []
    t = ats.get("tailoring") or {}
    tailored = f" · before → after tailoring: {t['before']}% → {t['after']}%" if t.get("after") is not None else ""
    return [f"    - ATS match: {ats_headline(ats)}{tailored}",
            *([f"    - Employer's system: {system_summary(ats['system'], is_rough(ats))}"] if ats.get("system") else []),
            *([f"    - Checks: {checks_line(ats['checks'])}"] if ats.get("checks") else [])]


def daily(app, run: dict | None = None) -> Path:
    t = app.tracker
    d = today()
    run = run or {}
    new = t.jobs(where="discovered_at=?", params=(d,))
    qualified = [r for r in new if r["stage"] in ("qualified", "prepared", "applied", "blocked")]
    best = [r for r in t.jobs(stage=["qualified", "prepared", "blocked", "manual", "review", "applied"])
            if (r["fit_score"] or 0) >= app.s.thresholds.review][:8]
    apps_today = t.applications("a.application_date=?", (d,))
    submitted = [a for a in apps_today if a["submission_status"] == "Submitted"]
    unconfirmed = [a for a in apps_today if a["submission_status"] == "Pending"]
    failed = t.applications("a.submission_status='Failed' AND a.updated_at LIKE ?", (d + "%",))
    prepared = t.jobs(stage="prepared")
    blocked = t.jobs(stage="blocked")
    manual = t.jobs(stage="manual")
    questions = t.open_questions()
    custom = [r for r in t.jobs(where="cv_version LIKE ?", params=("%_CV_" + d + "%",))]
    issues = Counter()
    for r in t.jobs(where="cv_report IS NOT NULL AND discovered_at>=?", params=((date.today() - timedelta(days=7)).isoformat(),)):
        for c in json.loads(r["cv_report"]).get("parsing", []):
            if c["status"] != "pass":
                issues[f"{readability_label(c['name'])}: {c['detail']}"] += 1
    due = t.applications("a.follow_up_date<=? AND a.current_status IN ('Applied','Unconfirmed','In Review')", (d,))
    email = (run.get("monitor") or {}).get("email", {})

    L = [f"# Daily Run — {d}", "", "## Job discovery"]
    L.append(f"- New opportunities found: **{len(new)}**" + (f" (sources: {', '.join(f'{k} {v}' for k, v in run.get('sources', {}).items())})" if run.get("sources") else ""))
    rescored = run.get("rescore") or {}
    if rescored.get("rescored") or rescored.get("rechecked"):
        L.append("- Scores worked out again, as your Fact bank, master CV, Application answers or Preferences "
                 "changed: "
                 f"**{len(rescored['rescored'])}**"
                 + (f" (checks only: **{len(rescored['rechecked'])}**)" if rescored["rechecked"] else ""))
    if rescored.get("ats_match_redone"):
        L.append(f"- ATS matches worked out again, as the way the ATS match is worked out was updated: "
                 f"**{len(rescored['ats_match_redone'])}**")
    if rescored.get("ats_match_waiting"):
        L.append(f"- ATS matches waiting for your AI option to be worked out again, as the way the ATS match is worked "
                 f"out was updated: **{len(rescored['ats_match_waiting'])}** (the next Run where it answers does it)")
    if app.s.onboarding_needed:
        L.append(f"- **{app.s.onboarding_needed}** Jobs found are kept as new: nothing is scored, prepared or "
                 "applied to until then.")
    if app.llm.unavailable_reason:
        L.append(f"- AI unavailable for the rest of this Run ({app.llm.unavailable_reason}): "
                 "rules-based scoring used from then on")
    if run.get("expire"):
        L.append(f"- Expired (not applied to, older than {app.s.expire_after_days} days): "
                 f"**{len(run['expire'])}**")
    thresholds = app.s.thresholds
    L.append(f"- Qualified (eligible + score ≥ {thresholds.apply}): **{len(qualified)}**")
    L.append(f"- In review queue ({thresholds.review}-{thresholds.apply - 1} or eligibility to verify): "
             f"**{len(t.jobs(stage='review'))}**")
    L.append("- Best opportunities:" if best else "- Best opportunities: none yet")
    for r in best:
        L += _best_job(t, r, fit_of(r, thresholds))
        L += _ats_line(ats_of(r))
    L += ["", "## Application activity"]
    if run.get("apply_mode_note"):
        L.append(f"- Apply mode: {run['apply_mode_note']}. To submit, run `gmj apply <id> --mode assisted`.")
    L += [f"- Submitted (confirmed): **{len(submitted)}**" + "".join(f"\n  - {a['company']} — {a['title']} ({a['confirmation_evidence'] or ''})" for a in submitted),
          f"- Submitted but unconfirmed: **{len(unconfirmed)}**",
          f"- Prepared, awaiting your review/submit: **{len(prepared)}**" + "".join(f"\n  - {_link(r)} → `gmj apply {r['uid'][:8]} --mode assisted`" for r in prepared[:8]),
          f"- Blocked by missing information: **{len(blocked)}** ({len(questions)} open question(s) → `gmj pending`)",
          f"- Apply manually (account-based portals): **{len(manual)}**" + "".join(f"\n  - {_link(r)} — {r['notes']}" for r in manual[:8]),
          f"- Failed submissions: **{len(failed)}**" + "".join(f"\n  - {a['company']}: {a['notes']}" for a in failed)]
    L += ["", "## CV and ATS",
          f"- Job-specific CVs generated today: **{len(custom)}**"]
    for r in t.jobs(where="cv_version IS NOT NULL AND cv_version<>'' AND discovered_at=?", params=(d,))[:10]:
        L.append(f"  - {r['company']}: {Path(r['cv_version']).name} ({decision_words(r['cv_assessment'])})")
    L.append("- Recurring ATS/parsing warnings: " + ("; ".join(f"{k} ×{v}" for k, v in issues.most_common(4)) or "none"))
    L += ["", "## Follow-up",
          f"- Follow-ups due (no reply sent automatically): **{len(due)}**" + "".join(f"\n  - {a['company']} — {a['title']} (applied {a['application_date']})" for a in due),
          "- Recruiter responses: " + ("email monitor not run in this Run" if not email else
                                       f"email monitor off ({email['skipped']})" if "skipped" in email else
                                       ("; ".join(email.get("updates", [])) or "none")),
          f"- Next scheduled run: {schedule_note(app.s)}"]
    out = app.s.data_dir / "reports" / f"{d}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out


def weekly(app) -> Path:
    t = app.tracker
    since = (date.today() - timedelta(days=7)).isoformat()
    apps = t.applications("a.application_date>=?", (since,))
    by_status = Counter(a["current_status"] for a in t.applications())
    responded = [a for a in apps if a["current_status"] in ("Interview", "Assessment", "Rejected", "Offer", "Info Requested",
                                                                  "Offer Accepted", "Offer Declined")]
    by_cv = Counter((decision_words(a["cv_assessment"]), a["current_status"]) for a in t.applications())
    gaps, addable = Counter(), Counter()
    for r in t.jobs(where="cv_report IS NOT NULL AND discovered_at>=?", params=((date.today() - timedelta(days=30)).isoformat(),)):
        rep = json.loads(r["cv_report"])
        gaps.update(rep.get("gaps", []))
        addable.update(rep.get("addable", []))
    L = [f"# Weekly review — week ending {today()}", "",
         f"- Applications submitted in the last 7 days: **{len([a for a in apps if a['submission_status'] == 'Submitted'])}** "
         f"(+{len([a for a in apps if a['submission_status'] == 'Pending'])} unconfirmed)",
         f"- Responses this week: **{len(responded)}**" + "".join(f"\n  - {a['company']}: {a['current_status']}" for a in responded),
         "- All-time status mix: " + ", ".join(f"{k or 'n/a'} {v}" for k, v in by_status.most_common()),
         "- Outcome by CV type: " + (", ".join(f"{cv}/{st}: {n}" for (cv, st), n in by_cv.most_common(8)) or "no data yet"),
         "", "## Master CV recommendations (from job descriptions of the last 30 days)"]
    for k, n in addable.most_common(5):
        L.append(f"- Surface **{k}** in the master CV (you have it; {n} JDs asked for it)")
    for k, n in gaps.most_common(5):
        L.append(f"- Recurring gap **{k}** ({n} JDs) — only add if you gain/verify the experience; prepare honest interview framing")
    if not (addable or gaps):
        L.append("- Not enough assessed jobs yet.")
    pend = t.applications("a.submission_status='Pending'")
    L += ["", "## Pending verification", *(f"- {a['company']} — {a['title']} (since {a['application_date']})" for a in pend)] if pend else []
    out = app.s.data_dir / "reports" / f"weekly_{today()}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out


def schedule_note(settings) -> str:
    f = settings.data_dir / "schedule.json"
    if not f.exists():
        return "no recurring schedule installed (`gmj schedule install`)"
    info = json.loads(f.read_text(encoding="utf-8"))
    from .scheduler import WEEKDAYS, days_words
    return f"{info.get('method')} — {days_words(info.get('days') or WEEKDAYS)} {info.get('daily')} and {info.get('weekly')} ({info.get('timezone')})"
