# 01: A citation counts however the AI wraps it, and spoiled matches are redone

GitHub issue #5 (tickets 01 and 02 merged, as the Candidate chose: the repair only matters with the fix).

**What to build:**
- The rating step drops square brackets, quotes and spaces around each cited reference before the guard checks it.
  The guard is unchanged. The rating instructions ask for each reference as written inside the brackets, without them.
- A version of the ATS match's reading joins the ATS inputs freshness records. A stored match recording another
  version, or none, is out of date: the next Run and `gmj rescore` redo its rating, reusing the stored requirement
  analysis. Jobs applied to or closed keep theirs. `gmj show` words the reason as "the way the ATS match is worked
  out".

See spec: ATS match citations (Solution; Implementation Decisions).

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Seam: Acme AI's ratings with bracketed citations give the same stored match as the bare ones
- [x] A bracketed language citation counts; a bracketed citation the CV doesn't hold, and credit with none, stay unknown
- [x] A match stored without the version is out of date; `gmj rescore` redoes it with one rating call and no extraction
- [x] An applied Job keeps its match; `gmj show` says why the score is out of date

## Comments

- **Reading a citation:** `ats_match.bare_reference` peels square brackets, straight or curly quotes, backticks and
  spaces, in any nesting (`" [ c1_r1_b4 ] "`), before the unchanged guard checks it against what the CV holds.
- **The version:** `freshness.ATS_READING` ("2") is recorded as the ATS input `freshness.ATS_READING_INPUT`, always
  through `Assessment.with_checks` (a recheck keeps the version its ratings were read with). `gmj show` names it
  "the way the ATS match is worked out".
- **Redo:** a change to that input alone redoes only the ATS match (`App._redo_ats_match`: the stored requirement
  analysis, one rating call, the checks and tailoring kept up to date; the Fit score untouched), also for
  `gmj rescore <job>`. While the AI isn't available, or fails half-way, an AI match stays as it is, out of date
  (`ats_match_waiting`), rather than being replaced by the rough estimate; changed answers are still rechecked.
- Review fixes (PR #11): the force path, the waiting list returned by `rescore`, one constant for the input, the Tailored
  CV "after" test, wording aligned in the spec.
- Second review: an AI that answers with no requirement to quote no longer leaves the Job waiting on every rescore;
  waiting matches show in the daily report and the Run's counts; a Job with a Tailored CV is tested (one rating call
  per CV, no extraction).
