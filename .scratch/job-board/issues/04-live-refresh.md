# 04: Live refresh

**What to build:** While the board is open it refreshes by itself every few seconds, highlights cards that just
moved, and shows "Run in progress" in the header while a Run is going, so the Candidate can watch a Run work. See
spec: Job board (Runs).

**Blocked by:** 03 (Read-only Kanban)

**Status:** resolved

- [x] The interface exposes a cheap "what changed since X" view, or a version stamp, that the page polls
- [x] Cards that changed column since the last poll are highlighted
- [x] The header reflects a Run in progress, then its finished time and mode

## Comments

- Implemented in ticket commit f5e4f19; merged into `spec/job-board` in merge commit c8feeb3.
