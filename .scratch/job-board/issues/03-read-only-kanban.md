# 03: Read-only Kanban

**What to build:** `gmj ui` starts the board on the Candidate's machine only and opens it in the browser. It shows
every column:

| Before submitting | After submitting |
|---|---|
| Qualified | Unconfirmed |
| Review | Submitted |
| Ready | In process |
| Needs you (with each Job's reason) | Offer |
| | Closed |

Low-fit and filtered-out Jobs sit behind a toggle. Each card shows:
- company and title;
- Fit score with its word;
- the top strengths and lacking items;
- time in the column;
- time since submission and follow-up date, where relevant.

A header shows the last Run and its Apply mode. The page loads nothing from outside the machine and rejects
cross-site requests. See spec: Job board (Delivery, Local security, Board model).

**Blocked by:** 02 (Runs are recorded), transparent-scores 01 (One explanation format)

**Status:** resolved

- [x] `gmj ui` serves one page on the loopback address, reuses a running instance, and opens the browser
- [x] Requests with a foreign Host or Origin, or without the per-launch token on state-changing calls, are rejected
- [x] The column mapping covers every stage and Application status, as listed in the spec
- [x] Card summaries contain no internal ids or codes; ATS match is omitted when absent
- [x] The page references no external resources
- [x] Tested through the board's JSON interface against a throwaway workspace

## Comments

- 2026-11-24: merged in d5208c5 from ticket commit df14707 (+ merge cd1e0b0 with 01); 417 tests green (65 new in tests/test_board.py).
- Endpoints: GET / (page, token in a meta tag), GET /api/board (header, columns, hidden), GET /api/instance (running-board discovery). New routes go in Handler.READS; state changes send X-Board-Token (page JS api() adds it).
- Layout: src/give_me_jobs/board/ (model.py: columns, reasons, times, header, card_key; server.py: stdlib server, Host/Origin/token guard, start/running/launch, port 5627 + 10 fallbacks; page.html: no build, nonce CSP, nothing external). gmj ui. Test helpers: BoardClient, serving(), board fixture, autouse browser_opened guard.
- Notes for later tickets: server.clock swappable; settings load once per launch (ticket 10 must reload); a tracker per request and fit_of per card per request (ticket 04 polling cost); card keys are opaque hashes (look Jobs up by scanning); time-in-column via model.EVENT_COLUMNS; model.draft_letter() treats any prepared letter as a draft until ticket 08; model.NOT_INTERESTED duplicates actions.NOT_INTERESTED; not-yet-scored Jobs sit behind the "Low fit and filtered out" toggle.
