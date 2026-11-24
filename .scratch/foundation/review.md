# Code review: spec/foundation vs main (6164b2f), 2026-11-24

Two independent reviewers looked at the branch. Standards checked it against CLAUDE.md, ADR-0001, the glossary and
the code-smell baseline. Spec checked it against the Foundation spec and tickets 04–09. The "Fix" lines are the
orchestrator's decisions. One implementer applies every fix marked **fix** in a single pass.

## Standards

- **ADR-0001: no violation.** No personal data and no secrets appear in the diff.
- **Use glossary words (hard).** The README quick start says "first cycle", but the glossary avoids "cycle" and uses
  "Run". **Fix.**
- **Three names for the same fallback.** The text says "rules-based scoring", "heuristic scoring only" and
  "(heuristic)" for one thing. **Fix:** use **Rules-based scoring** everywhere the Candidate sees it, and add that
  term to `GLOSSARY.md`: "Scoring done without AI, from the keyword taxonomy and fixed rules only." _Avoid_:
  heuristic.
- **CLAUDE.md is out of date.** Its Useful commands still use bare `python -m pytest` and `gmj`, and it still says
  Claude Code is the AI layer only "when no API key is configured". **Fix:** use the `uv run …` forms, and say Claude
  Code is the default AI provider.
- **`llm.py` checks the provider name in several places (judgement call).** `provider == "claude_code"` appears in
  four places, plus a fifth in `cli._ai_status`, which also reaches into the AI wrapper's internals. **Fix:** put
  each provider behind one small object, have `LLM` hand calls to it, and move the sign-in check into `llm.py` so
  doctor only displays the result.
- **`scheduler.py` repeats things (judgement call).**
  - The `TASKS` names are re-spelled in several places.
  - The wrapper path is built twice.
  - `daemon()` still uses a hard-coded `root/data`.
  - Log file names differ between cron and Windows.

  **Fix:** use one source for task names, wrapper paths and log names, and make `daemon` use `data_dir`.
- **Duplicated test helpers (judgement call).** Four copies write fake executables, three run `gmj` as a subprocess,
  and two make workspaces in folders with accented names. **Fix:** move them into shared helpers in
  `tests/conftest.py`, or a test-helpers module.
- **The same error-string format appears three times** in `sources/__init__.py`. **Fix:** extract one helper.
- **Unclear names:** `_found()` and the `without` variable. **Fix:** rename them.

## Spec

- **No Fact bank, but jobs still get scored (story 6).** `evaluate` and `run-daily` score jobs against an empty
  profile. Those jobs leave `new`, may be sent to the AI, and this would repeat every weekday through the schedule.
  **Fix:** with no Fact bank, `evaluate`, `run-daily` and `discover --evaluate` refuse with "onboarding needed".
  Jobs stay in `new` and nothing goes to the AI. The daily report and `doctor` say onboarding is needed. A scheduled
  Run exits cleanly with that note.
- **Git identity (setup step 4, story 13).** Setup sets only the hook path. The identity is personal, so setup must
  not hard-code one. **Fix:** setup checks for a repo-local identity. If there is none, it prints how to set one with
  a GitHub no-reply address and continues without failing. Record this reading of the spec in the ticket comment.
- **Cron schedule (stories 4 and 30).** The cron lines don't add the Claude Code folder to PATH and don't set UTF-8
  mode. **Fix:** do both, the same way the Windows wrapper does.
- **SmartRecruiters "0 open roles" for unknown boards.** **Fix:** report it as "0 open roles (SmartRecruiters can't
  tell an unknown board from an empty one)".
- **No network guard for tests that run `gmj` as a program.** **Fix:** the shared subprocess helper points the
  `HTTP(S)_PROXY`/`ALL_PROXY` environment variables at a dead loopback port, with `NO_PROXY` covering loopback, so any
  real request fails fast.
- **The printed output of `gmj sources check` is untested.** **Fix:** add a CLI-level test using fake board answers.
- **Setup stopped running `gmj init`,** so the baseline ATS report is no longer produced. **Fix:** setup runs
  `gmj init`, which already skips the baseline when no Fact bank exists, in place of plain `doctor`.
- **End users get the dev extras.** **Fix:** setup installs without them. The README tells contributors to run
  `uv sync --extra dev`.
- **Watchlist: Remote, dLocal and Deel were removed** rather than corrected or kept. **Accepted:** nothing we support
  can read their boards (each is on its own career site), and the Candidate was told. **No change.**
- **"Apply mode stays dry run" isn't enforced for scheduled Runs.** A scheduled Run in assisted mode would wait for a
  person who isn't there. **Fix:** a scheduled Run treats assisted as dry run (prepare and fill, never submit) and
  says so in the report. Auto is honoured only when the Candidate chose it.
- **The AI fallback is too broad.** It also trips on generic "rate limit" or "oauth" text, and timeouts never trip
  it. **Fix:** trip on clear usage-limit and auth failures only. Also trip after two consecutive timeouts in one Run.
  Test both.
- **Accepted as-is:** `GMJ_SKIP_SCHEDULE`, the doctor's "installed for another folder" check, removing
  `ANTHROPIC_API_KEY` from the Claude Code environment, and `--disable-slash-commands`.

## Summary

- **Standards:** 9 findings. The worst is the provider-name checks spread through the AI wrapper.
- **Spec:** 12 findings. The worst is jobs being scored with no Fact bank, made worse by the unattended schedule.

## Resolution

All items marked **Fix** were applied on `ticket/foundation-review` (8 commits) and merged into `spec/foundation` as ebc161d. Suite: 182 passed, 0 failed, 0 skipped. Note: schedules installed before this merge use the old wrapper commands until setup (or `gmj schedule install`) is re-run.
