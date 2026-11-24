# 02: Runs are recorded

**What to build:** Every Run is recorded with its start, end, Apply mode, status (in progress, finished, failed) and
counts, and every Job remembers the Run that first found it. This is what the board's header, live refresh and Latest
search tab read. See spec: Job board (Runs).

**Blocked by:** foundation 03 (Git repository with commit guard)

**Status:** ready-for-agent

- [ ] A daily Run (live or offline) creates a Run record that is "in progress" while running and "finished" or "failed" afterwards, with counts
- [ ] Jobs first ingested during a Run point to that Run; Jobs seen again keep their original Run
- [ ] The current and previous Runs can be listed, newest first
