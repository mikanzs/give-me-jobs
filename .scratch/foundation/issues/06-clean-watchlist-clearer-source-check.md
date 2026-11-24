# 06: Clean watchlist, clearer source check

**What to build:** The company watchlist only contains boards that answer:
- Teachable is removed.
- Nubank, Remote, dLocal and Deel are checked against their public careers pages, then corrected (board name or ATS)
  or kept if correct.

The source check distinguishes "board not found", "ok, 0 open roles" and "ok, N roles". See spec: Foundation
(Watchlist).

**Blocked by:** 03 (Git repository with commit guard)

**Status:** resolved

- [x] Teachable is gone; each of the four zero-result boards is verified and either corrected or kept, with a note of what was checked
- [x] `gmj sources check` prints the three outcomes distinctly
- [x] The outcome classification is covered by tests with fake responses (no real network)

## Comments

- Merged into `spec/foundation` as c2dd5cd (ticket commit 7ce7558). Clean merge, no conflicts. Suite after merge:
  116 passed, 1 failed (the known network-dependent `test_full_pipeline_block_answer_submit`).
- Watchlist findings (checked 2026-11-24):
  - Nubank moved from Greenhouse to Ashby (107 roles).
  - Teachable removed (404).
  - Remote, dLocal and Deel removed: their roles now live on their own hiring sites (apply.remote.com,
    app.nodi.global, jobs.deel.com), which no adapter reads.
  - SmartRecruiters answers "0 open roles" even for a token that doesn't exist.
