# 06: Clean watchlist, clearer source check

**What to build:** The company watchlist only contains boards that answer:
- Teachable is removed.
- Nubank, Remote, dLocal and Deel are checked against their public careers pages, then corrected (board name or ATS)
  or kept if correct.

The source check distinguishes "board not found", "ok, 0 open roles" and "ok, N roles". See spec: Foundation
(Watchlist).

**Blocked by:** 03 (Git repository with commit guard)

**Status:** ready-for-agent

- [ ] Teachable is gone; each of the four zero-result boards is verified and either corrected or kept, with a note of what was checked
- [ ] `gmj sources check` prints the three outcomes distinctly
- [ ] The outcome classification is covered by tests with fake responses (no real network)
