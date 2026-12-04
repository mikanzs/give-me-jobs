# 02: Jobspresso in, We Work Remotely out

**What to build:**
- **Remove We Work Remotely:**
  - the source and its setting;
  - its Preferences option;
  - its README mention.

  The Candidate decided this on 2026-12-03: applying through it needs a paid plan. Jobs it already found stay in the
  tracker.
- **Add Jobspresso.** Read the robots-clean `https://jobspresso.co/jobs/feed/` (WP Job Manager RSS) once per Run.
  Keep only Product roles by the item's category or title, and take location, company and published date from the
  feed.
  - Terms allow personal, non-commercial viewing only. Note that in the settings comment.
  - Add it to the Preferences source options.

See `docs/research/job-sources.md`.

**Blocked by:** 01

**Status:** resolved

- [x] We Work Remotely is gone from code, settings, Preferences and README; old tracker rows still show
- [x] Jobspresso Jobs come in from a recorded feed fixture (no real network in tests), Product only, with posting dates
- [x] Jobspresso can be switched off in Preferences

## Comments

- 2026-12-03: done in eeefba4 (merged a93f1e0); suite 801 passed.
