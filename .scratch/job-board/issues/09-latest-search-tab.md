# 09: Latest search tab

**What to build:** A second tab lists every Job first found in the most recent Run, ranked by Fit score. Each row
shows:
- Fit score and ATS match (when present);
- Eligibility;
- source, company and title;
- the posting's age.

Filtered-out Jobs sit collapsed at the bottom with their reasons. A picker selects earlier Runs, and a row opens the
same detail as its card. See spec: Job board (Runs, Latest search).

**Blocked by:** 02 (Runs are recorded), 05 (Card detail)

**Status:** resolved

- [x] The interface returns a Run's Jobs ranked by Fit score, with filtered-out Jobs separated and carrying their reasons
- [x] Earlier Runs are selectable, newest first
- [x] Rows open the shared card detail

## Comments

- Implemented in ticket commit 04af9e7; merged into `spec/job-board` in merge commit c0e6e29.
