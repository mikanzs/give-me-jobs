# 02: "No relocation needed" reads as "relocation required"

**Found:** while building ticket 01 (2026-12-03). It predates that ticket.

**Problem:** "No relocation needed, we hire across Latin America." gets INELIGIBLE: the relocation rule matches
"relocation … needed" and misses the "No" before it.

**What to build:**
- The relocation rule ignores a negated relocation ("No relocation needed", "relocation not required", "without
  relocating"), using the shared `eligibility.negated()` style of rule where it fits.
- Table tests for those phrasings, plus "Relocation to Berlin required" and "Must relocate" staying INELIGIBLE.
- All other existing verdicts stay pinned.

**Blocked by:** none

**Status:** resolved

## Comments

- 2026-12-03 e15747d, 411cc43: negated, hedged and conditional relocation and office requirements are waived
  (`eligibility.waived`/`required`); a move to Brazil or LATAM never excludes.
- 2026-12-05 869cce0: "outside X" excludes X only when said of the hiring scope ("we hire (people) outside LATAM"),
  never of who applies or works. 6edbdd0: a test dated 20 Nov fell past `max_age_days`; it is now dated from today.
- Review (`../review.md`, p4/p5): a condition waives only when it leaves the Candidate out; "if hired" binds.
