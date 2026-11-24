"""Tracker export: XLSX (Applications, Promising not submitted, Pending questions) + CSV."""
from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

APP_COLUMNS = ["Application ID", "Company", "Position", "Job URL", "Application URL", "Location", "Remote status",
               "Publication date", "Discovery date", "ATS platform", "Job Fit Score", "CV assessment", "CV version",
               "Cover letter", "Application date", "Submission status", "Employer application ID", "Current status",
               "Follow-up date", "Notes"]
PROMISING_COLUMNS = ["Job ID", "Company", "Position", "Stage", "Job Fit Score", "Remote status", "Location",
                     "Publication date", "ATS platform", "CV assessment", "Job URL", "Notes"]


def _rows(tracker):
    from .cv.ats import decision_words
    apps = []
    for a in tracker.applications():
        apps.append([a["app_id"], a["company"], a["title"], a["job_url"], a["application_url"], a["location"],
                     a["eligibility"], a["published_at"], a["discovered_at"], a["ats"], a["fit_score"],
                     decision_words(a["cv_assessment"]),
                     a["cv_version"], a["cover_letter"], a["application_date"], a["submission_status"], a["employer_app_id"],
                     a["current_status"], a["follow_up_date"], " | ".join(x for x in [a["notes"], a["confirmation_evidence"]] if x)])
    prom = [[r["uid"][:8], r["company"], r["title"], r["stage"], r["fit_score"], r["eligibility"], r["location"],
             r["published_at"], r["ats"], decision_words(r["cv_assessment"]), r["url"], r["notes"]]
            for r in tracker.jobs(stage=["qualified", "review", "prepared", "blocked", "manual"])]
    qs = [[q["id"], q["job_uid"][:8], q["question"], q["reason"], q["options"]] for q in tracker.open_questions()]
    return apps, prom, qs


def export(app) -> tuple[Path, Path]:
    apps, prom, qs = _rows(app.tracker)
    out = app.s.data_dir / "applications_tracker.xlsx"
    wb = Workbook()
    for i, (title, cols, rows) in enumerate([("Applications", APP_COLUMNS, apps),
                                             ("Promising (not submitted)", PROMISING_COLUMNS, prom),
                                             ("Pending questions", ["Question ID", "Job ID", "Question", "Why blocked", "Options"], qs)]):
        ws = wb.active if i == 0 else wb.create_sheet()
        ws.title = title[:31]
        ws.append(cols)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F3A5F")
        for r in rows:
            ws.append(r)
        for j, col in enumerate(cols, 1):
            width = max([len(str(col))] + [len(str(r[j - 1] or "")) for r in rows[:200]])
            ws.column_dimensions[get_column_letter(j)].width = min(max(width + 2, 10), 60)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
    wb.save(out)
    csv_path = app.s.data_dir / "applications_tracker.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(APP_COLUMNS)
        w.writerows(apps)
    return out, csv_path
