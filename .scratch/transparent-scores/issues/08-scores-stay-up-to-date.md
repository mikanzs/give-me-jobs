# 08: Scores stay up to date

**What to build:** When the Candidate's Fact bank, Application answers or Preferences change, the affected Fit scores,
ATS match ratings and checks are recalculated, so nothing shown is stale. Requirement analysis is still reused while
the posting is unchanged. See spec: Transparent scores (No-AI fallback and cost).

**Blocked by:** 02 (Fit weights and industries as Preferences), 05 (The three separate checks)

**Status:** ready-for-agent

- [ ] Editing a Fact bank bullet, an Application answer or a Preference marks affected scores stale, and the next Run (or an explicit rescore) recomputes them
- [ ] Unchanged postings reuse their cached requirement analysis during the recompute
- [ ] Explanations record what inputs they were computed from, so staleness is detectable
