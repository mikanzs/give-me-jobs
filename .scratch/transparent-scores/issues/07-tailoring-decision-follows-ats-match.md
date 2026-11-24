# 07: Tailoring decision follows ATS match

**What to build:** The decision to use the CV as-is, lightly optimise it, write a custom CV or ask for review is
based on the same ATS match the Candidate sees. After a Tailored CV is built, the ATS match is recomputed on it, so
the explanation shows before → after (for example "64% → 82%"). Decisions are shown in plain words. See spec:
Transparent scores (Tailoring decision).

**Blocked by:** 04 (ATS match calculation)

**Status:** ready-for-agent

- [ ] The tailoring decision is derived from the ATS match percent, the unmet Must-haves that could be truthfully surfaced, and readability failures
- [ ] After tailoring, the explanation holds both the master-CV and Tailored-CV values
- [ ] Candidate-facing output names the decision in plain words, never as an internal code
- [ ] A Job whose ATS match is high and readability clean is used as-is (no needless tailoring)
