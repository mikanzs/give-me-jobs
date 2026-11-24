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

**Status:** ready-for-agent

- [ ] A Greenhouse Job's explanation carries the native label mapped from percent and tier, plus Greenhouse tips and file limit
- [ ] An iCIMS Job uses the general model with the "ranks against other applicants" note
- [ ] A Job on an unknown system uses the general model
- [ ] Each model records its verification status and research citation; unverified facts are marked as such
- [ ] Changing a model's data changes the output without code changes
