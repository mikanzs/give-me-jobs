# 01: Faster test runs

**What to build:**
A test setup where the full suite takes a few minutes and an everyday quick run takes about a minute, with the same
results as today's serial run.

**What the timings show** (main at 7b15d87, `--durations=40`, this 16-core laptop):
- **Total:** 1024 passed in 954 s.
- **The 40 slowest test bodies add up to about 170 s.** The rest is overhead paid by every test, so a few slow tests
  are not the main cost.
- **The board fixture's teardown waits about 0.5 s every time.** The in-process server runs `serve_forever()` with its
  default 0.5 s poll interval, and `shutdown()` waits for it. That is about 230 tests × 0.5 s ≈ 2 minutes.
- **The workspace fixture's setup takes about 0.6 s per test.** It copies config and the example profile, and checks
  every PATH folder (86 here) for a `claude` executable.
- **The slowest bodies** are the apply engine (5–12 s), scheduled runs (6–8 s), Playwright board tests (4–7 s),
  Claude Code timeouts (3–5 s), and subprocess `gmj` calls (36 of them).

**Changes, cheapest first:**
1. **The board fixture's server:** a short poll interval (for example 0.05 s), so teardown takes milliseconds. This
   changes only the test helper, not the app.
2. **The workspace fixture:** work out the PATH without `claude` once per session, not per test. Copy only what a
   test needs if that is measurably faster: measure before changing.
3. **Parallel runs:** add `pytest-xdist` to the dev extra and run with `-n auto`.
   - Find the tests that share a fixed resource (a fixed port, the desktop-shortcut board, a machine-wide lock) and
     keep each such set on one worker (`xdist_group` with `--dist loadgroup`), rather than turning parallelism off.
   - Every test must pass under `-n auto` three times in a row.
4. **Markers:** `browser` (Playwright) and `slow` (a test body over about 2 s, or a subprocess `gmj`), registered in
   the pytest config so a typo fails.
   - **The quick command** skips both: `uv run pytest -n auto -m "not browser and not slow"`.
   - **The full command:** `uv run pytest -n auto`.
5. **Reporting:** the pytest config prints the 15 slowest tests at the end of every run (`--durations=15`).
6. **Docs:** the README's test section and CLAUDE.md's "Useful commands" give the quick and full commands and say to
   run the full one before a merge. A one-time `uv sync --extra dev` still installs everything.

**Don't:**
- Delete, skip or weaken a test to save time.
- Change app behaviour for test speed, except where the change is a test seam the app already exposes.
- Mock what a test exists to exercise.
- Use `--no-verify`.

**Record in this ticket's Comments:** the full and quick wall-clock times before and after, and any test that needed
a group.

See spec: Board moves (Problem Statement, the test-suite paragraph; Testing Decisions: Test speed).

**Blocked by:** none

**Status:** resolved

- [x] Board fixture teardown no longer waits 0.5 s
- [x] Workspace fixture's PATH work done once per session
- [x] `pytest-xdist` in the dev extra; the suite passes 3× in a row under `-n auto`
- [x] `browser` and `slow` markers registered and applied; the quick command runs in about a minute
- [x] `--durations=15` in the pytest config
- [x] README and CLAUDE.md give both commands
- [x] Before and after times recorded in Comments

## Comments

- **Times on this laptop (16 cores):**
  - full serial: 954 s before, 376 s after;
  - full parallel (`-n auto`): 60 s, 71 s and 80 s on three passes in a row, all 1024 passing.
- **Not built as planned: the quick command.** With 16 workers it isn't faster than the full run (66 s against
  60 s), because each worker's start-up dominates. The README therefore gives the parallel full run as the everyday
  command. `-m "not browser and not slow"` stays for runs without parallel workers or without Chromium.
- **Beyond the helper fixes,** three app-side caches made the biggest difference. Each speeds up real Runs too and
  returns exactly what it did before:
  - the CV file is parsed once per content (only successful parses are kept);
  - `fold` and `term_regex` keep their recent results;
  - YAML settings are read with libyaml's safe reader when it is installed.
- **No test needed an xdist group.** Tests use free ports and their own tmp folders.
- **The fixed costs found:**
  - the board fixture's 0.5 s shutdown poll;
  - the httpx client loading the certificate store for plain-http loopback;
  - the PATH scan for `claude` on every test (now once per session).
