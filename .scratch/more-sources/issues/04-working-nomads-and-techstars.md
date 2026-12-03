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

**Status:** ready-for-agent

- [ ] Both parse from recorded fixtures and respect their limits
- [ ] Both can be switched on in Preferences
