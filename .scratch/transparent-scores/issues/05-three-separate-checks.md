# 05: The three separate checks

**What to build:** Next to the ATS match, and never averaged into it, each Job gets three checks:
- **Knockout check (pass / fail / unknown).** Resolved only from Application answers and the Job's Eligibility.
  A failure reads "likely auto-rejected if this employer set that question". An unknown points to the Application
  answer to give.
- **Title & seniority (aligned / stretch / mismatch).** Uses the Fact bank's verbatim titles and years.
- **CV readability.** The existing parsing checks plus format and file size, framed as "risk of not being scored".

See spec: Transparent scores (Separate checks).

**Blocked by:** 04 (ATS match calculation)

**Status:** resolved

- [x] Knockout requirements (work authorization, country or timezone, language, licence or certification, on-site or relocation, minimum years) are resolved from Application answers and Eligibility only
- [x] A null Application answer yields "unknown" plus a pointer to that answer; a contradicting answer yields the conditional failure wording
- [x] Title & seniority compares the posting with the Fact bank's verbatim titles and years
- [x] Readability includes format and size limits and uses "risk of not being scored" wording
- [x] None of the checks changes the ATS match percent

## Comments

- 2026-11-24: merged in c97c6fb from ticket commit 840f349 (+ merges 6ad4a28, 2f03ff8 reconciling with 07); 262 tests green (26 new in tests/test_ats_checks.py). Code: checks.py.
- Shape (ats_explanation.checks): knockout {status, summary, items [{kind, quote, status, answer_key, answer, detail}]}; title {status, posting_title, posting_level, your_title, your_level, years_required, years, detail}; readability {status: low|some|high|unchecked, summary, file, limits {formats, max_mb, source}, items [{name, label, status, detail}]}. Percent never touched.
- cv.ats.readability_failures(cv_path, checks, limits) now uses the readability check (07 wired). Ticket 06: pass FileLimits(formats, max_mb, source) to App.checks(j, el=None, limits=...) and cv.ats.assess(..., limits=...); App.assess_cv currently passes the general limits (PDF/DOCX <= 2.5 MB). el=None rebuilds Eligibility from the stored row (reusable by 08).
- Choices: "minimum years" uses the Fact bank's pm_start years; profile.example answers gained licences_and_certifications: {}; an unanswered language points to identity.<lang>_level.
