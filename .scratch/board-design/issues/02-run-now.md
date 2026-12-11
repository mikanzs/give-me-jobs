# 02: Run now, with the Run's status in the header

**What to build:**
- **One Run at a time,** enforced in `runs.daily`, so it holds for the schedule, the terminal and the board:
  - a Run started while another is in progress is refused, saying when the running one started;
  - `gmj run-daily` prints that and exits non-zero;
  - a Run left `in_progress` whose process is gone counts as **interrupted**: it doesn't block and is shown as such.
    Record what you need to know (e.g. the Run's process id) so this works on Windows.
- **`POST /api/run`** (token-checked) starts `gmj run-daily` as its own detached process with no console window
  (`processes.NO_WINDOW`), not `--scheduled`, and answers at once. While a Run is in progress it answers with the
  refusal instead. Tests use a fake launcher; no real Run starts in the suite.
- **The header:**
  - a "Run now" button beside the Run status;
  - before the first Run: "No Run yet";
  - running: "Running since 14:02 · Dry run"; the button is disabled and reads "Running…";
  - after: "Last Run today at 09:00, finished at 09:12 · Dry run", or "failed" with the reason, or "interrupted";
  - times in the computer's local time, with the existing `_moment` wording;
  - a refusal or a failed start is said next to the button.
- **Assisted and Auto:** the button asks first, in plain words: Assisted opens the browser and asks before each
  submit; Auto submits applications that pass every guard. Dry run starts at once.
- The header and columns update by the existing live refresh while the Run works and when it ends.

Design check (see spec): the header before a Run, running, finished, failed and interrupted, plus the Assisted
confirm, light and dark, 1366 and 390 wide.

See spec: Board design (Run now; Implementation Decisions; Testing Decisions).

**Blocked by:** 01

**Status:** resolved

- [x] `runs.daily` refuses a second Run, and an interrupted Run doesn't block (tests)
- [x] `gmj run-daily` reports the refusal and exits non-zero
- [x] `POST /api/run` starts the Run detached with no window, refuses while one runs, needs the token (tests)
- [x] `model.header` gives running / finished / failed / interrupted wording in local time (tests)
- [x] Assisted and Auto ask first; Dry run starts at once
- [x] The browser smoke test clicks Run now (stubbed launcher) and sees "Running…", then the finished header
- [x] Design check done

## Comments

- Implemented in ticket commit ece7de8; merged into `spec/board-design` in merge commit da141bb. Suite 967 passed.
  Design check reviewed by the orchestrator. Decisions: the page sends the Apply mode it showed (409 if Preferences
  changed since); a board-started Run logs to `data/logs/run-now.log`; no Run within 60 s reads as not started;
  interrupted = the Run's process is gone or its id was reused (creation time; macOS treats a live id as the Run).
