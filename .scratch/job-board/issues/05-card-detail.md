# 05: Card detail

**What to build:** Opening a card shows:
- the Eligibility verdict with the posting's own words;
- the full Fit breakdown;
- buttons to open the Tailored CV, the Cover letter and the application screenshots;
- a timeline of everything that happened to the Job;
- links to the posting and the application page.

See spec: Job board (Card detail).

**Blocked by:** 03 (Read-only Kanban)

**Status:** resolved

- [x] Detail includes the Eligibility evidence, the Fit explanation, the timeline events in order, and the posting and application links
- [x] Files open from the board, and only files belonging to that Job inside the data folder can be served
- [x] No internal ids or codes appear in the detail

## Comments

- Implemented in ticket commit 45fea13; merged into `spec/job-board` in merge commit 820698d.
