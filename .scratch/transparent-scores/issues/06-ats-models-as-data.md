# 06: Rules per hiring system, kept as data

**What to build:** An ATS model per system (Greenhouse, Lever, Ashby, Workable, Workday, SmartRecruiters, iCIMS, Gupy)
plus a general model, kept as data that cites the ATS candidate-matching research note. When a Job's system is known,
its model shapes the estimate and its explanation:
- whether the system scores at all, and how;
- its native label (for example "on Greenhouse this would likely show as Good");
- which inputs count (for example whether form answers feed the match);
- file limits;
- legitimate tips;
- verification status ("partly unverified" or "general rules").

Unknown or unmodelled systems use the general model. iCIMS, which ranks against the applicant pool, uses the general
model with a note. See spec: Transparent scores (ATS models as data).

**Blocked by:** 05 (The three separate checks)

**Status:** resolved

- [x] A Greenhouse Job's explanation carries the native label mapped from percent and tier, plus Greenhouse tips and file limit
- [x] An iCIMS Job uses the general model with the "ranks against other applicants" note
- [x] A Job on an unknown system uses the general model
- [x] Each model records its verification status and research citation; unverified facts are marked as such
- [x] Changing a model's data changes the output without code changes

## Comments

- 2026-11-24: merged in 353db6d from ticket commit 43a3cce (+ merge 93ef97a reconciling with 08); 307 tests green (29 in tests/test_ats_models.py).
- Data: config/ats_models.yaml (paths.ats_models; Settings.ats_models): research, models.<general|greenhouse|lever|ashby|workable|workday|smartrecruiters|icims|gupy> with name, feature, scores, how, scoring, native_labels, inputs, file_limits, tips, verification, citation, optional note/estimate_with (iCIMS -> general).
- ATS explanation gains a system block; App._shape(j, ats, el) recomputes checks + system + input fingerprints on every path (evaluate, rescore, assess_cv, answers-only).
- Native labels are gmj's own mapping (no vendor publishes thresholds; output says so); rough estimates get no native label. Hardcoded ATS_NOTES removed (claims not in the research note).
- Not fingerprinted: config/ats_models.yaml (edits apply on next rescore / gmj rescore).
