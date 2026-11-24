# 05: The three separate checks

**What to build:** Next to the ATS match, and never averaged into it, each Job gets three checks:
- **Knockout check (pass / fail / unknown).** Resolved only from Application answers and the Job's Eligibility.
  A failure reads "likely auto-rejected if this employer set that question". An unknown points to the Application
  answer to give.
- **Title & seniority (aligned / stretch / mismatch).** Uses the Fact bank's verbatim titles and years.
- **CV readability.** The existing parsing checks plus format and file size, framed as "risk of not being scored".

See spec: Transparent scores (Separate checks).

**Blocked by:** 04 (ATS match calculation)

**Status:** ready-for-agent

- [ ] Knockout requirements (work authorization, country or timezone, language, licence or certification, on-site or relocation, minimum years) are resolved from Application answers and Eligibility only
- [ ] A null Application answer yields "unknown" plus a pointer to that answer; a contradicting answer yields the conditional failure wording
- [ ] Title & seniority compares the posting with the Fact bank's verbatim titles and years
- [ ] Readability includes format and size limits and uses "risk of not being scored" wording
- [ ] None of the checks changes the ATS match percent
