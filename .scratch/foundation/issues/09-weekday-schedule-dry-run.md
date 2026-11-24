# 09: Weekday schedule in dry run

**What to build:** Setup installs weekday Runs at 09:00 Brasília time (America/Sao_Paulo) and the Monday 08:30 weekly
review, in dry-run mode.
- The Windows scheduled-task wrapper enables UTF-8, puts the Claude Code location found at install time on its PATH,
  and logs to the data folder.
- `gmj doctor` shows whether the schedule is installed and when the next Run is.

See spec: Foundation (Schedule).

**Blocked by:** 04 (Output never crashes when redirected), 07 (uv-based setup), 08 (Claude Code as the default AI)

**Status:** ready-for-agent

- [ ] `gmj schedule show` on Windows produces wrappers that set UTF-8 mode and include the Claude Code path
- [ ] Setup installs the schedule; re-running setup replaces it rather than duplicating it
- [ ] Apply mode stays dry run
- [ ] `gmj doctor` reports schedule status and the next Run time
