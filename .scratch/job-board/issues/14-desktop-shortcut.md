# 14: Desktop shortcut

**What to build:** Setup on Windows creates a desktop shortcut that opens the board without a terminal, reusing the
board if it is already running. See spec: Job board (Delivery).

**Blocked by:** 03 (Read-only Kanban), foundation 07 (uv-based setup)

**Status:** resolved

- [x] Setup creates the shortcut, and re-running setup doesn't duplicate it
- [x] Launching the shortcut opens the board; launching it again reuses the running board
- [x] No console window is left for the Candidate to manage

## Comments

- 2026-11-25: implemented in ticket commit 4b80ea6; merged into `spec/job-board` in merge commit 5ff4f3d (433 tests green).
