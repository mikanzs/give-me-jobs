# 09: Weekday schedule in dry run

**What to build:** Setup installs weekday Runs at 09:00 Brasília time (America/Sao_Paulo) and the Monday 08:30 weekly
review, in dry-run mode.
- The Windows scheduled-task wrapper enables UTF-8, puts the Claude Code location found at install time on its PATH,
  and logs to the data folder.
- `gmj doctor` shows whether the schedule is installed and when the next Run is.

See spec: Foundation (Schedule).

**Blocked by:** 04 (Output never crashes when redirected), 07 (uv-based setup), 08 (Claude Code as the default AI)

**Status:** resolved

- [x] `gmj schedule show` on Windows produces wrappers that set UTF-8 mode and include the Claude Code path
- [x] Setup installs the schedule; re-running setup replaces it rather than duplicating it (verified against the
  fake Task Scheduler and crontab; the real install on this machine is still pending and will be done by the
  orchestrator)
- [x] Apply mode stays dry run
- [x] `gmj doctor` reports schedule status and the next Run time

## Comments
- Merged into `spec/foundation` as 8367e58 (ticket commit 2f4d42f). Full suite: 158 passed, 2 skipped (the
  `setup.sh` variants; no POSIX shell on this machine). No merge conflicts.
- `GMJ_SKIP_SCHEDULE=1` skips the schedule step in setup.
- Scheduler tools (`schtasks`, `crontab`) are now found via PATH, so tests can put fakes first. No test reaches the
  real scheduler.
- Wrappers and logs live under `paths.data_dir`. The wrappers switch cmd to code page 65001, set PYTHONUTF8=1, and
  put the Claude Code folder found at install time on PATH.
- `gmj doctor` shows the schedule status and the next Run.
- A failed `schtasks /Create` gives a clean `schedule not installed: ...` error with exit code 1, but that path is
  untested.
- The real install must run from the main checkout, because the tasks point at the folder they were installed from.
