# 04: Working Nomads and Techstars Jobs (low priority)

**What to build:**
- **Working Nomads:** read its free JSON API `https://www.workingnomads.com/api/exposed_jobs/` and keep only
  Product roles.
- **Techstars Jobs** (a Getro board): read `https://jobs.techstars.com/jobs?q=product%20manager`'s `__NEXT_DATA__`.
  - Keep remote roles only.
  - Keep at least 1 s between requests (robots `Crawl-delay: 1`).
  - Never use api.getro.com: its robots.txt disallows it.

Both go in Preferences, off by default, because they yield few Jobs for LATAM.

**Blocked by:** 01

**Status:** resolved

- [x] Both parse from recorded fixtures and respect their limits (Working Nomads only; Techstars held back, see Comments)
- [x] Both can be switched on in Preferences (Working Nomads only)

## Comments

- 2026-12-03: Working Nomads done in 3a85b99 (merged 3545a07); suite 809 passed. **Techstars Jobs was not built:** its board links to Techstars' Terms of Use, whose section 5.B bans bots, scrapers and AI tools with no exception, which fails the spec's terms rule. It is left out like Apply Chill; the Candidate can revisit. See `docs/research/job-sources.md`.
