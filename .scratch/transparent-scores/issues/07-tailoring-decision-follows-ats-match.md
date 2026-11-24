# 07: Tailoring decision follows ATS match

**What to build:** The decision to use the CV as-is, lightly optimise it, write a custom CV or ask for review is
based on the same ATS match the Candidate sees. After a Tailored CV is built, the ATS match is recomputed on it, so
the explanation shows before → after (for example "64% → 82%"). Decisions are shown in plain words. See spec:
Transparent scores (Tailoring decision).

**Blocked by:** 04 (ATS match calculation)

**Status:** resolved

- [x] The tailoring decision is derived from the ATS match percent, the unmet Must-haves that could be truthfully surfaced, and readability failures
- [x] After tailoring, the explanation holds both the master-CV and Tailored-CV values
- [x] Candidate-facing output names the decision in plain words, never as an internal code
- [x] A Job whose ATS match is high and readability clean is used as-is (no needless tailoring)

## Comments

- 2026-11-24: merged in 7f65ba8 from ticket commit ec0724d; 236 tests green (16 new in tests/test_tailoring_decision.py).
- Thresholds (cv/ats.py): >= 80% with no surfaceable Must-have and no failed parsing check -> use as-is; 60-79% -> light optimisation; < 60% -> custom CV. Earlier rules first: failed mandatory requirement -> needs review; failed readability or different language -> custom CV; high match with a surfaceable Must-have -> light.
- Before/after in ats_explanation["tailoring"]: decision, reasons, surface, before, after, tailored {percent, up_to, tier, points, out_of, requirements}, cv, note. rate()/rough() accept cv=; tailor.build() returns (path, changes, cv).
- Plain words via cv.ats.decision_words. Follow-ups: ticket 05 must switch cv.ats.readability_failures() to its readability check; a forced re-evaluation drops the tailoring block (ticket 08 owns freshness).
