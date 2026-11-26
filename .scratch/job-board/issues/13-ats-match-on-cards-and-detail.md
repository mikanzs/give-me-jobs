# 13: ATS match on cards and in detail

**What to build:** Cards and Latest search rows show the ATS match as "Estimate". Where the employer's system is
known, it appears in that system's own words (for example "on Greenhouse this would likely show as Good"), together
with before → after tailoring.

The card detail shows the full breakdown:
- requirements with quotes and ratings;
- the "up to" range;
- the tier;
- the Knockout, title & seniority and CV readability checks;
- the system's notes and tips.

Nothing is shown until the match has been calculated. See spec: Job board, Transparent scores.

**Blocked by:** 05 (Card detail), transparent-scores 05 (The three separate checks), transparent-scores 06 (ATS
models as data), transparent-scores 07 (Tailoring decision follows ATS match)

**Status:** resolved

- [x] Cards show percent, "Estimate", the native label when available, and before → after when tailored
- [x] Detail shows requirements, ratings with evidence, the "up to" range, tier, the three checks, and the system's notes and tips
- [x] Jobs without a calculated ATS match show no ATS number anywhere

## Comments

- Implemented in ticket commit edd5d07; merged into `spec/job-board` in merge commit fb99a5e.
