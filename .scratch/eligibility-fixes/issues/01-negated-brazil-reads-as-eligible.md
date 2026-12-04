# 01: A posting that excludes Brazil reads as "Hires where you live"

**Found:** in the card-glance review (2026-12-03). It predates that spec.

**Problem:** a posting saying "Not open to candidates in Brazil." gets the verdict "Hires where you live".
- The weak Brazil mention counts as a positive signal.
- A negation in the same clause isn't recognised.
- Location tags already ignore negated places (`filters/location_tags.py`); Eligibility doesn't.

**What to build:**
- Eligibility treats a negated or excluded Brazil or LATAM mention as a restriction, not as a positive signal.
- Use the negation and exclusion helper the location tags use.
- Table tests cover "Not open to candidates in Brazil", "Anywhere except Brazil", "excluding LATAM" and
  "Brazil-based".
- All other existing verdicts stay pinned.

**Blocked by:** none

**Status:** resolved

## Comments

- 2026-12-03: done in df32966, e8dbd88, f84f3bf (merged 12547bc); suite 854 passed. An excluded Brazil/LATAM is INELIGIBLE ("Excludes Brazil: …"). The shared `eligibility.negated()` (also used by location tags) counts an exclusion only where it governs the place; "don't hire outside Brazil" is not one. Orchestrator probes: welcoming phrasings keep their main verdicts. 13 verdicts change vs main, all real exclusions. Known limit: "candidates based outside Brazil" is not caught (a missed exclusion beats hiding a good Job).
