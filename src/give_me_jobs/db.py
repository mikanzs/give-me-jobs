"""SQLite application tracker. History is append-only: nothing is ever deleted."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import date, datetime
from pathlib import Path

from . import processes, records, wording
from .models import ATS_SOURCES, Job
from .textutil import now_iso, today

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  uid TEXT PRIMARY KEY, source TEXT, external_id TEXT, company TEXT, title TEXT,
  url TEXT, apply_url TEXT, location TEXT, workplace TEXT, published_at TEXT,
  discovered_at TEXT, ats TEXT, description TEXT, tags TEXT, salary TEXT,
  dedupe_key TEXT,
  stage TEXT DEFAULT 'new',          -- new | filtered_out | low_fit | review | qualified | prepared | blocked | applied | closed
  eligibility TEXT, eligibility_evidence TEXT,
  role_tier TEXT,
  fit_score INTEGER, fit_breakdown TEXT, fit_reasons TEXT, fit_method TEXT,
  fit_explanation TEXT,              -- json: the Fit explanation (see explanation.py)
  ats_explanation TEXT,              -- json: the ATS match explanation (see ats_match.py)
  cv_assessment TEXT, cv_report TEXT, cv_version TEXT,
  cover_letter TEXT,
  cover_letter_state TEXT,           -- not_needed | draft | approved | dropped | missing (see cover_letter.py)
  cover_letter_required INTEGER,     -- 1 once the application form is known to require a Cover letter
  flags TEXT,                        -- json list (e.g. prompt-injection, duplicate-of)
  is_active INTEGER DEFAULT 1, active_checked_at TEXT,
  notes TEXT,
  found_in_run INTEGER               -- the Run that first found it (runs.id); none when found outside a Run
);
CREATE INDEX IF NOT EXISTS idx_jobs_dedupe ON jobs(dedupe_key);
CREATE TABLE IF NOT EXISTS applications (
  app_id TEXT PRIMARY KEY,           -- internal id APP-YYYYMMDD-NNN
  job_uid TEXT UNIQUE REFERENCES jobs(uid),
  dedupe_key TEXT,
  application_url TEXT,
  cv_version TEXT, cover_letter TEXT,
  application_date TEXT,
  submission_status TEXT,            -- Submitted | Pending | Failed
  employer_app_id TEXT,
  current_status TEXT,               -- Applied | In Review | Interview | Assessment | Rejected | Offer | Withdrawn
                                     -- | Offer Accepted | Offer Declined
  follow_up_date TEXT,
  confirmation_evidence TEXT,
  mode TEXT, notes TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, job_uid TEXT, at TEXT, kind TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS pending_questions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, job_uid TEXT, question TEXT, field_type TEXT,
  options TEXT, reason TEXT, answer TEXT, created_at TEXT, answered_at TEXT,
  UNIQUE(job_uid, question)
);
CREATE TABLE IF NOT EXISTS requirement_analyses (
  posting_hash TEXT PRIMARY KEY,     -- sha256 of the posting text (see ats_match.posting_hash)
  requirements TEXT,                 -- json: the posting's Must-haves and Nice-to-haves, before any rating
  analysed_at TEXT
);
CREATE TABLE IF NOT EXISTS emails (
  msg_id TEXT PRIMARY KEY, received_at TEXT, sender TEXT, subject TEXT,
  classification TEXT, job_uid TEXT, processed_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT, ended_at TEXT,
  apply_mode TEXT,                   -- the mode the Run used: dry_run | assisted | auto
  status TEXT,                       -- in_progress | finished | failed | interrupted
  counts TEXT,                       -- json: found, new, evaluated, qualified, ... and the apply outcomes
  detail TEXT,                       -- why it failed, or what held it back (e.g. onboarding needed)
  pid INTEGER                        -- the process id of the program doing the Run
);
"""

ADDED_COLUMNS = {"jobs": {"fit_explanation": "TEXT", "ats_explanation": "TEXT", "found_in_run": "INTEGER",
                          "cover_letter_state": "TEXT", "cover_letter_required": "INTEGER",
                          "placed": "TEXT",   # json {stage, notes}: where a Job the Candidate moved came from
                          "reopen": "TEXT"},  # json {stage, notes, placed}: what reopening a Closed Job restores
                 "runs": {"pid": "INTEGER"}}
"""Columns added after a tracker may already exist: created on open when missing, and nothing else changes."""

SOURCE_PRIORITY = {s: 0 for s in ATS_SOURCES}  # ATS boards beat aggregators (they carry the real apply URL)


CHOSEN_STAGES = ("review", "manual")
"""The stages the Candidate can put a Job in themselves (board-moves 04). A Job's `placed` (where it came from) only
describes a Job in one of these: moving it anywhere else forgets it, unless the move restores one."""

LOCK_WAIT_SECONDS = 10.0
"""How long a write waits for another writer to finish (SQLite retries the lock in short steps until then)."""


def _run(row: sqlite3.Row) -> dict:
    """A Run record as callers read it: its counts decoded, and interrupted when it was left in progress by a program
    that is gone (turned off, killed)."""
    run = {**dict(row), "counts": json.loads(row["counts"] or "{}")}
    if run["status"] == "in_progress" and not _working(run):
        run["status"] = "interrupted"
    return run


def _working(run: dict) -> bool:
    """Whether the program doing this Run is still running (a Run recorded before programs were, never)."""
    return processes.alive(run.get("pid"), datetime.fromisoformat(run["started_at"]))


class RunInProgress(Exception):
    """A Run was refused: another one is in progress (`run`, as `Tracker.runs` reads it). The message says when that
    one started, in plain words."""

    def __init__(self, run: dict, now: datetime | None = None):
        super().__init__(wording.run_refused(run, now or datetime.now()))
        self.run = run


class Tracker:
    """Two writers may share the tracker at once (a scheduled Run and the board). Write-ahead logging lets reads and a
    write go on together; a write meeting another one retries for a few seconds instead of failing; and every write
    commits at once, so no lock is held while the agent does slow work (the AI, the browser)."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), timeout=LOCK_WAIT_SECONDS)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")  # kept in the file: every later connection uses it too
        self.conn.executescript(SCHEMA)
        self._add_missing_columns()

    def _add_missing_columns(self) -> None:
        for table, columns in ADDED_COLUMNS.items():
            have = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            for name, kind in columns.items():
                if name not in have:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        self.conn.commit()

    # ---------- jobs ----------
    def upsert_job(self, job: Job, run: int | None = None) -> tuple[str, str]:
        """Insert a job, found in `run` when a Run found it. Returns (uid, outcome) where outcome is
        new | known | duplicate; a Job seen again keeps the Run that first found it."""
        c = self.conn
        if c.execute("SELECT 1 FROM jobs WHERE uid=?", (job.uid,)).fetchone():
            return job.uid, "known"
        dup = c.execute("SELECT uid, source FROM jobs WHERE dedupe_key=? LIMIT 1", (job.dedupe_key,)).fetchone()
        if dup:
            # Same company + title from another source: keep one record, upgrade URLs if the new one is the ATS original.
            if job.source in ATS_SOURCES and dup["source"] not in ATS_SOURCES:
                c.execute("UPDATE jobs SET url=?, apply_url=?, ats=?, description=CASE WHEN length(?)>length(description) THEN ? ELSE description END WHERE uid=?",
                          (job.url, job.apply_url, job.ats, job.description, job.description, dup["uid"]))
            self.event(dup["uid"], "duplicate_seen", f"{job.source}: {job.url}")
            c.commit()
            return dup["uid"], "duplicate"
        d = job.to_dict()
        c.execute(
            """INSERT INTO jobs (uid, source, external_id, company, title, url, apply_url, location, workplace,
               published_at, discovered_at, ats, description, tags, salary, dedupe_key, flags, found_in_run)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (d["uid"], d["source"], d["external_id"], d["company"], d["title"], d["url"], d["apply_url"] or d["url"],
             d["location"], d["workplace"], d["published_at"], today(), d["ats"], d["description"],
             json.dumps(d["tags"]), d["salary"], d["dedupe_key"], "[]", run),
        )
        self.event(job.uid, "discovered", f"{job.source}: {job.url}")
        c.commit()
        return job.uid, "new"

    def update_job(self, uid: str, **fields) -> None:
        if not fields:
            return
        if fields.get("stage") not in (None, *CHOSEN_STAGES) and "placed" not in fields:
            fields["placed"] = None  # out of a stage the Candidate chose: where it came from no longer applies
        for k, v in list(fields.items()):
            if isinstance(v, (dict, list)):
                fields[k] = json.dumps(v, ensure_ascii=False)
        cols = ", ".join(f"{k}=?" for k in fields)
        self.conn.execute(f"UPDATE jobs SET {cols} WHERE uid=?", (*fields.values(), uid))
        self.conn.commit()

    def add_flag(self, uid: str, flag: str) -> None:
        row = self.job(uid)
        flags = json.loads(row["flags"] or "[]") if row else []
        if flag not in flags:
            flags.append(flag)
            self.update_job(uid, flags=flags)

    def job(self, uid: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM jobs WHERE uid=? OR uid LIKE ?", (uid, f"{uid}%")).fetchone()

    def uids(self) -> list[str]:
        """Every tracked Job's uid, without reading the rest of its row."""
        return [r[0] for r in self.conn.execute("SELECT uid FROM jobs")]

    def jobs(self, stage: str | list[str] | None = None, where: str = "", params: tuple = ()) -> list[sqlite3.Row]:
        q, p = "SELECT * FROM jobs WHERE 1=1", list(params)
        if stage:
            stages = [stage] if isinstance(stage, str) else stage
            q += f" AND stage IN ({','.join('?' * len(stages))})"
            p = stages + p
        if where:
            q += f" AND ({where})"
        return self.conn.execute(q + " ORDER BY COALESCE(fit_score,-1) DESC, discovered_at DESC", p).fetchall()

    # ---------- applications ----------
    def already_applied(self, job_uid: str) -> bool:
        row = self.job(job_uid)
        key = row["dedupe_key"] if row else None
        r = self.conn.execute(
            "SELECT 1 FROM applications WHERE (job_uid=? OR dedupe_key=?) AND submission_status IN ('Submitted','Pending')",
            (job_uid, key)).fetchone()
        return bool(r)

    def applications_today(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM applications WHERE application_date=? AND submission_status IN ('Submitted','Pending')",
                                 (today(),)).fetchone()[0]

    def new_app_id(self) -> str:
        prefix = f"APP-{date.today():%Y%m%d}-"
        n = self.conn.execute("SELECT COUNT(*) FROM applications WHERE app_id LIKE ?", (prefix + "%",)).fetchone()[0]
        return f"{prefix}{n + 1:03d}"

    def application(self, job_uid: str) -> sqlite3.Row | None:
        """The Job's Application, if it has one (a Job has at most one)."""
        return self.conn.execute("SELECT * FROM applications WHERE job_uid=?", (job_uid,)).fetchone()

    def record_application(self, job_uid: str, **fields) -> str:
        row = self.conn.execute("SELECT app_id FROM applications WHERE job_uid=?", (job_uid,)).fetchone()
        fields["updated_at"] = now_iso()
        if row:
            cols = ", ".join(f"{k}=?" for k in fields)
            self.conn.execute(f"UPDATE applications SET {cols} WHERE job_uid=?", (*fields.values(), job_uid))
            app_id = row["app_id"]
        else:
            app_id = self.new_app_id()
            job = self.job(job_uid)
            fields.update(app_id=app_id, job_uid=job_uid, dedupe_key=job["dedupe_key"] if job else None)
            cols = ", ".join(fields)
            self.conn.execute(f"INSERT INTO applications ({cols}) VALUES ({','.join('?' * len(fields))})", tuple(fields.values()))
        self.conn.commit()
        return app_id

    def set_status(self, job_uid: str, status: str, detail: str = "") -> None:
        self.conn.execute("UPDATE applications SET current_status=?, updated_at=? WHERE job_uid=?", (status, now_iso(), job_uid))
        self.event(job_uid, "status", records.status_event(status, detail))
        self.conn.commit()

    def applications(self, where: str = "", params: tuple = ()) -> list[sqlite3.Row]:
        q = """SELECT a.*, j.company, j.title, j.url AS job_url, j.location, j.eligibility, j.published_at,
                      j.discovered_at, j.ats, j.fit_score, j.cv_assessment, j.notes AS job_notes
               FROM applications a JOIN jobs j ON j.uid=a.job_uid"""
        if where:
            q += f" WHERE {where}"
        return self.conn.execute(q + " ORDER BY a.application_date DESC", params).fetchall()

    # ---------- events / questions / emails ----------
    def event(self, job_uid: str, kind: str, detail: str = "") -> None:
        self.conn.execute("INSERT INTO events (job_uid, at, kind, detail) VALUES (?,?,?,?)", (job_uid, now_iso(), kind, detail))
        self.conn.commit()  # never left open while the Run goes on: it would hold up every other writer

    def timeline(self, job_uid: str) -> list[sqlite3.Row]:
        """Everything that happened to the Job, oldest first: each event's time, kind and detail."""
        return self.conn.execute("SELECT at, kind, detail FROM events WHERE job_uid=? ORDER BY id", (job_uid,)).fetchall()

    def timelines(self) -> dict[str, list[sqlite3.Row]]:
        """Every Job's timeline (see `timeline`), by Job, read at once."""
        out: dict[str, list[sqlite3.Row]] = {}
        for event in self.conn.execute("SELECT job_uid, at, kind, detail FROM events ORDER BY id"):
            out.setdefault(event["job_uid"], []).append(event)
        return out

    def add_question(self, job_uid: str, question: str, field_type: str, options: list | None, reason: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO pending_questions (job_uid, question, field_type, options, reason, created_at) VALUES (?,?,?,?,?,?)",
            (job_uid, question, field_type, json.dumps(options or []), reason, now_iso()))
        self.conn.commit()

    def open_questions(self, job_uid: str | None = None) -> list[sqlite3.Row]:
        """The unanswered Pending questions (of one Job, or of every Job). A Closed Job's questions wait on nobody."""
        q = ("SELECT q.* FROM pending_questions q JOIN jobs j ON j.uid=q.job_uid "
             "WHERE q.answer IS NULL AND j.stage != 'closed'")
        return self.conn.execute(q + (" AND q.job_uid=?" if job_uid else "") + " ORDER BY q.id",
                                 (job_uid,) if job_uid else ()).fetchall()

    def open_question_counts(self) -> dict[str, int]:
        """How many unanswered Pending questions each Job has (Jobs with none are left out)."""
        return dict(self.conn.execute(
            "SELECT job_uid, COUNT(*) FROM pending_questions WHERE answer IS NULL GROUP BY job_uid").fetchall())

    def question(self, qid: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM pending_questions WHERE id=?", (qid,)).fetchone()

    def answer_question(self, qid: int, answer: str) -> None:
        self.conn.execute("UPDATE pending_questions SET answer=?, answered_at=? WHERE id=?", (answer, now_iso(), qid))
        self.conn.commit()

    def answered(self, job_uid: str) -> dict[str, str]:
        rows = self.conn.execute("SELECT question, answer FROM pending_questions WHERE job_uid=? AND answer IS NOT NULL", (job_uid,))
        return {r["question"]: r["answer"] for r in rows}

    # ---------- requirement analyses (the ATS match's AI reading of a posting, reused until the text changes) ----------
    def requirement_analysis(self, posting_hash: str) -> list[dict] | None:
        row = self.conn.execute("SELECT requirements FROM requirement_analyses WHERE posting_hash=?",
                                (posting_hash,)).fetchone()
        return json.loads(row["requirements"]) if row else None

    def save_requirement_analysis(self, posting_hash: str, requirements: list[dict]) -> None:
        self.conn.execute("INSERT OR REPLACE INTO requirement_analyses VALUES (?,?,?)",
                          (posting_hash, json.dumps(requirements, ensure_ascii=False), now_iso()))
        self.conn.commit()

    # ---------- runs (one pass of the agent's routine; see GLOSSARY.md, Run) ----------
    def start_run(self, apply_mode: str) -> int:
        """Records a Run starting now, in progress, done by this program; its id. Only one Run is in progress at a
        time: while another one's program is still running this one is refused (RunInProgress) and nothing is
        recorded. Runs left in progress by a program that is gone are recorded as interrupted first."""
        self.conn.execute("BEGIN IMMEDIATE")  # no other Run starts between the look and the record
        try:
            for run in map(_run, self.conn.execute("SELECT * FROM runs WHERE status='in_progress' ORDER BY id")):
                if run["status"] == "in_progress":
                    raise RunInProgress(run)
                self.conn.execute("UPDATE runs SET status='interrupted' WHERE id=?", (run["id"],))
            cur = self.conn.execute("INSERT INTO runs (started_at, apply_mode, status, counts, pid) VALUES (?,?,?,?,?)",
                                    (now_iso(), apply_mode, "in_progress", "{}", os.getpid()))
        except BaseException:
            self.conn.rollback()
            raise
        self.conn.commit()
        return cur.lastrowid

    def running_run(self) -> dict | None:
        """The Run in progress now (its program still running), or None."""
        found = [run for run in map(_run, self.conn.execute("SELECT * FROM runs WHERE status='in_progress'"))
                 if run["status"] == "in_progress"]
        return found[-1] if found else None

    def end_run(self, run_id: int, status: str, counts: dict, detail: str = "") -> None:
        """Records the Run ending now: finished or failed, with what it counted and, if anything, why. (A Run never
        ended stays in_progress; once its program is gone it reads as interrupted, see `_run`.)"""
        self.conn.execute("UPDATE runs SET ended_at=?, status=?, counts=?, detail=? WHERE id=?",
                          (now_iso(), status, json.dumps(counts, ensure_ascii=False), detail, run_id))
        self.conn.commit()

    def runs(self, limit: int | None = None) -> list[dict]:
        """Every Run (or the `limit` most recent), newest first."""
        rows = self.conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (-1 if limit is None else limit,))
        return [_run(r) for r in rows]

    def found_in(self, run_id: int | None) -> list[sqlite3.Row]:
        """The Jobs this Run found first, in the order it found them."""
        return self.conn.execute("SELECT * FROM jobs WHERE found_in_run=? ORDER BY rowid", (run_id,)).fetchall()

    def found_counts(self) -> dict[int, int]:
        """How many Jobs each Run found first (Runs that found none are left out)."""
        return dict(self.conn.execute(
            "SELECT found_in_run, COUNT(*) FROM jobs WHERE found_in_run IS NOT NULL GROUP BY found_in_run").fetchall())

    def latest_run(self) -> dict | None:
        """The most recent Run (the current one while it is in progress), or None before the first."""
        latest = self.runs(limit=1)
        return latest[0] if latest else None

    def email_seen(self, msg_id: str) -> bool:
        return bool(self.conn.execute("SELECT 1 FROM emails WHERE msg_id=?", (msg_id,)).fetchone())

    def save_email(self, msg_id, received_at, sender, subject, classification, job_uid) -> None:
        self.conn.execute("INSERT OR IGNORE INTO emails VALUES (?,?,?,?,?,?,?)",
                          (msg_id, received_at, sender, subject, classification, job_uid, now_iso()))
        self.conn.commit()

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
