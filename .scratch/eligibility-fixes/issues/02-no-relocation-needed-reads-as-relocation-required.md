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

**Status:** ready-for-agent
