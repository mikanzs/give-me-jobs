# 08: Scores stay up to date

**What to build:** When the Candidate's Fact bank, Application answers or Preferences change, the affected Fit scores,
ATS match ratings and checks are recalculated, so nothing shown is stale. Requirement analysis is still reused while
the posting is unchanged. See spec: Transparent scores (No-AI fallback and cost).

**Blocked by:** 02 (Fit weights and industries as Preferences), 05 (The three separate checks)

**Status:** resolved

- [x] Editing a Fact bank bullet, an Application answer or a Preference marks affected scores stale, and the next Run (or an explicit rescore) recomputes them
- [x] Unchanged postings reuse their cached requirement analysis during the recompute
- [x] Explanations record what inputs they were computed from, so staleness is detectable

## Comments

- 2026-11-24: merged in aa12f98 from ticket commit 507a498; 278 tests green (16 new in tests/test_scores_stay_up_to_date.py).
- Each explanation carries inputs (short hashes): Fit = Fact bank + scaled weights + preferred signals + apply/review/pre-filter thresholds; ATS = Fact bank + Application answers. App.stale(row) compares; rows without inputs count as stale. gmj show prints "Out of date".
- App.rescore() runs in run-daily after evaluate (report line with the count); gmj rescore [id] on demand. Fact bank/Preferences change -> Fit + ATS ratings + checks (cached requirement analysis reused); answers-only change -> checks only, no AI. Applied/closed never rescored.
- Tailoring kept on rescore/forced evaluate; "after" re-rated against the Tailored CV content saved as .json beside the DOCX (older tailored CVs get a note).
- First Run after merge rescores all existing Jobs once (1-2 AI calls each, no extraction). Not tracked as inputs yet: master CV file and keywords.yaml (follow-up).
