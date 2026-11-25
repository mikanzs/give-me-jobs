# 02: Runs are recorded

**What to build:** Every Run is recorded with its start, end, Apply mode, status (in progress, finished, failed) and
counts, and every Job remembers the Run that first found it. This is what the board's header, live refresh and Latest
search tab read. See spec: Job board (Runs).

**Blocked by:** foundation 03 (Git repository with commit guard)

**Status:** resolved

- [x] A daily Run (live or offline) creates a Run record that is "in progress" while running and "finished" or "failed" afterwards, with counts
- [x] Jobs first ingested during a Run point to that Run; Jobs seen again keep their original Run
- [x] The current and previous Runs can be listed, newest first

## Comments

- 2026-11-24: merged in a274ec4 from ticket commit f5d578b; 333 tests green (8 new in tests/test_runs.py).
- runs table: id, started_at, ended_at, apply_mode (the mode actually used), status (in_progress|finished|failed), counts {found, new, known, duplicate, evaluated, qualified, review, low_fit, filtered, rescored, rechecked, outcomes}, detail. Tracker: start_run, end_run, runs(limit=None) newest first, latest_run(). jobs.found_in_run set on insert via App.ingest(jobs, run) / Tracker.upsert_job(job, run) (empty for gmj discover/add).
- run-daily moved into runs.py (runs.daily(app, from_file, mode, scheduled)); CLI is a thin wrapper.
- Known gap: a Run killed outright stays in_progress (a later Run supersedes it in latest_run()).
