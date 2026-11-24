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

**Status:** ready-for-agent

- [ ] `gmj ui` serves one page on the loopback address, reuses a running instance, and opens the browser
- [ ] Requests with a foreign Host or Origin, or without the per-launch token on state-changing calls, are rejected
- [ ] The column mapping covers every stage and Application status, as listed in the spec
- [ ] Card summaries contain no internal ids or codes; ATS match is omitted when absent
- [ ] The page references no external resources
- [ ] Tested through the board's JSON interface against a throwaway workspace
