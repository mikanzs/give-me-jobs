# 05: Tests give the same result online and offline

**What to build:** The test suite never reaches the internet. The "is this job still open?" check is off in the test
workspace by default and gets its own tests against a fake HTTP responder. The pipeline test that failed online then
passes everywhere. See spec: Foundation (Hermetic tests).

**Blocked by:** 03 (Git repository with commit guard)

**Status:** resolved

- [x] The full-pipeline apply test passes with network access available
- [x] The open-posting check is tested with a fake responder for: 404, 200 with "closed" wording, plain 200, and unreachable
- [x] No test performs a real network request

## Comments

- Merged into `spec/foundation` as e298687 (ticket commit 646662a). Clean merge, no conflicts: the ticket branch already
  held foundation 04, and foundation 06 changed none of the ticket's files (`sources/base.py`, `tests/conftest.py`,
  two new test files). Suite
  after merge: 125 passed, 0 failed (`test_full_pipeline_block_answer_submit` now passes with network available).
- A pytest audit hook in `tests/conftest.py` (autouse `network_requests` fixture) refuses and records any address
  lookup or connection to a non-loopback host; a test fails if it tried. Loopback stays usable.
- The liveness tests (`tests/test_liveness.py`) run against an `httpx.MockTransport`, passed through the new
  `transport` argument of `sources.base.HTTP`: 404, 200 with "closed" wording, plain 200, unreachable.
- The `workspace` fixture turns `monitor.liveness_check` off in its copy of `config/settings.yaml` and no longer
  copies `config/settings.local.yaml`, so no test depends on the machine's local Preferences. Foundation 06's
  fake-board tests write their own `settings.local.yaml` into the workspace and pass under the guard.
- Gap: `gmj` run as a subprocess (seam 3, `tests/test_redirected_output.py`) is not covered by the audit hook,
  which only sees the pytest process. Those tests run `doctor` (AI provider `none`), an unknown command and
  `schedule show`, which make no HTTP calls today, but nothing enforces it.
