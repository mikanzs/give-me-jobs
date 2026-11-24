# 14: Desktop shortcut

**What to build:** Setup on Windows creates a desktop shortcut that opens the board without a terminal, reusing the
board if it is already running. See spec: Job board (Delivery).

**Blocked by:** 03 (Read-only Kanban), foundation 07 (uv-based setup)

**Status:** ready-for-agent

- [ ] Setup creates the shortcut, and re-running setup doesn't duplicate it
- [ ] Launching the shortcut opens the board; launching it again reuses the running board
- [ ] No console window is left for the Candidate to manage
