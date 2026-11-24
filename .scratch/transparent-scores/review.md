# Code review: spec/transparent-scores vs main (5828198), 2026-11-24

Two reviewers looked at the branch:
- **Standards:** checked it against CLAUDE.md, ADR-0001, the glossary, the conventions in `.scratch/foundation/review.md`, and the code-smell baseline.
- **Spec:** checked it against the Transparent scores spec, tickets 01–08 and the research note.

The "Fix" lines are the orchestrator's decisions. One implementer applies every **fix** in a single pass.

## Standards

ADR-0001: no violation.

**Hard breaches**
1. **Glossary _Avoid_ words in Candidate-facing text.** "you applied to this Job" (freshness) and "Jobs not yet applied to" (README); "stage: prepared" and raw ELIGIBLE/LIKELY codes in the daily report's best-Jobs lines. **Fix:** use the glossary words, i.e. Submitted, Ready, and plain eligibility words.
2. **Internal codes reach the Candidate.** **Fix:** every check renders labels, quotes and plain sentences only.
   - Check statuses print raw: pass/unknown, aligned/stretch/mismatch.
   - Dotted answer keys print as is (e.g. `work_eligibility.…`). Name the answer in plain words, and say where to set it.
   - "UNCLEAR" is used as a quote.
   - "(pm_start)" and the language codes print as is.
   - Stage codes in rescore and "out of date" print as is.
   - From the spec review: `cv tailor` prints `"status": "manual_review"`, `cv check` prints check names such as `unmet_mandatory`, and the daily report's parsing warnings print `single_column`.
3. **Shared test helpers (foundation review convention).** `_job`, `FakeAI` and `_evaluated` are copied across test files, and some tests import private helpers from other test modules. **Fix:** move them into `tests/helpers.py`, or into fixtures.

**Smells (judgement calls)**
- **Synonym-to-canonical lookup repeated** in `ats_match.canonical`, `scoring._preferred_in` and `cv/ats.assess`. **Fix:** one `Taxonomy` method used by all three.
- **Duplicated logic:** `Profile.proof` and `ats_match._bullets_with`, two `_sentences` helpers that use different list-marker sets, and two `_points`. **Fix:** keep one of each.
- **Apply/review thresholds and their 75/65 defaults read in four places.** **Fix:** one accessor.
- **Mysterious names:** `checks.shown()`, the `readability.readability` import alias, `CVAssessment.ats_note` (it now holds file limits), the two different `KINDS`, and `App._shape` / `App.ats_match` shadowing module names. **Fix:** rename.
- **Feature envy.** **Fix:**
  - the Tailored-CV helpers (`_cv_bullets` / `_cv_words` / `_cv_reading`) move to `cv/tailor`;
  - years and titles come from a `Profile` accessor, not dug out of the profile data in `App.checks`.
- **`method == "ai"/"rough"` branches in 5 places.** **Fix:** one small helper or attribute on the explanation.
- **`pipeline.App` grew by about 150 lines across ATS matching, checks, freshness, parse caching and Tailored-CV re-matching.** **Fix:** move that logic into a dedicated assessment module, with `App` delegating to it.
- **Dead code:** `CVAssessment.coverage`, `summary_alignment` and `keyword_weights` are no longer read. **Fix:** remove them unless something still uses them, and check the tests.
- **Explanations as string-keyed dicts.** **Accepted:** they're stored as JSON and the shape is documented. **No change.**

## Spec

**Missing or partial**
1. **ATS ratings show bullet ids, not the bullet text.** **Fix:** render the text, as Fit does.
2. **Gupy ranks applicants against each other but gets no note.** **Fix:** Gupy estimates with the general model and carries the "ranks against other applicants" note, keeping its own tips (Experiência / Habilidades).
3. **Lever's `inputs.reads` rests on a snippet-only source** but isn't marked unverified. **Fix:** mark it.
4. **An empty requirement extraction isn't cached**, so the AI is called again on every Run. **Fix:** cache empty results against the posting hash too.

**Not asked for**
1. **The "no cited bullet → unknown" guard means languages, education and certifications can never be met**, because they aren't bullets. **Fix:** a rating may cite a Fact bank field reference (language, education entry, certification) as well as a bullet id. The guard accepts only references that exist.
2. **`cv check <id>` stores an AI ATS match for any Job.** **Fix:** an explicit `cv check` may compute on demand. It stores the result only for Jobs that passed Eligibility and the pre-filter.
3. **Forced evaluate skips applied and closed Jobs and keeps the prepared/blocked/manual stages; the Tailored CV is saved as `.json`.** **Accepted:** this supports ticket 08. **No change.**

**Implemented but wrong**
1. **"Before" is rated against the whole Fact bank,** so "after" can never be higher. **Fix:**
   - Rate the headline ATS match and the "before" value against what the **master CV** shows, because an ATS reads the CV, not the Fact bank.
   - Requirements the Fact bank proves but the master CV doesn't show become "could be surfaced by tailoring". That feeds the decision.
   - Rate "after" against the Tailored CV.
2. **"Needs your review" still comes from the Fit AI's `unmet_mandatory` and a regex language check**, so it can disagree with a 95% match. **Fix:** base the decision only on the ATS match and the checks:
   - an unmet Must-have that the Fact bank can't prove (a real gap) → review;
   - a failed knockout → review;
   - a language mismatch from the checks → custom CV, as before.
3. **The minimum-years knockout uses the Fact bank's `pm_start`.** The spec says Application answers only. **Fix:** resolve it from the Application answers' years-of-experience field (`identity.years_pm_experience`). When that's missing, the result is unknown and points to that answer.
4. **A posting with no Nice-to-haves can't reach Tier A.** **Fix:** decided. With no Nice-to-haves, every Must-have met means **A** ("most of none" is vacuously met, as the research note's "all must-haves and most nice-to-haves" intends). The spec has been updated to match.

## Summary

- **Standards:** 4 hard findings plus about 10 smells. The worst is internal codes and config keys reaching the Candidate.
- **Spec:** 12 findings. The worst is "before" rated against the Fact bank instead of the master CV, which makes before → after meaningless.

## Resolution

All **Fix** items applied on `ticket/transparent-scores-review` (15b44ac, 0b72402, e24751b) and merged as 23c9538. Suite: 325 passed. Notes: the master CV file is now a fingerprinted input (first Run after merge rescores stored ATS matches); stored rating key renamed bullet_ids -> references; Gupy keeps its own file formats; apply/fields.py still derives years for forms from CV dates (follow-up).
