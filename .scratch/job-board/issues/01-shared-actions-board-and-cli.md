# 01: Shared actions for the board and the CLI (groundwork)

**What to build:** The actions that today live only inside CLI commands move into the agent core, and the CLI calls
them. The board will reuse the same operations, so the two can never disagree. The actions are:
- recording a status change;
- confirming a submission with evidence (including one the Candidate made themselves);
- answering a Pending question, with optional reuse;
- dismissing a Job as "not interested".

The tracker also tolerates two writers at once (a scheduled Run and the board) without failing on a lock. See spec:
Job board (Updates, Pending questions, Concurrency).

**Blocked by:** foundation 03 (Git repository with commit guard)

**Status:** resolved

- [x] Each action is an operation of the agent core; the CLI commands keep their current behaviour and output while calling them
- [x] Confirming a submission stores the evidence as confirmation evidence marked as confirmed by the Candidate, and creates the Application when none exists
- [x] Dismissing moves a Job to Closed with reason "not interested" and records a timeline event
- [x] Two concurrent writers don't fail with a database lock (write-ahead logging plus short retries)

## Comments

- 2026-11-24: merged in a5823e2 from ticket commit 3276d88; 352 tests green (19 new, incl. test_candidate_updates.py and test_tracker_concurrency.py).
- App.actions (actions.py): record_status(uid, status, note), confirm_submission(uid, evidence, status), answer(qid, text, remember), dismiss(uid), reused(); raise Refused with a plain-words reason (CLI prints it, exit 1). Constants STATUSES, BY_YOU, NOT_INTERESTED.
- Tracker: WAL + 10 s lock wait; every write (incl. 02's start_run/end_run) commits immediately; new reads application(uid), timeline(uid), question(qid). open_questions skips Closed Jobs.
- Deliberate refusals: unknown status, --submitted without --note, status on a Job with no Application, blank answer. Answering returns a Job to Qualified only if Blocked. No gmj dismiss command yet.
