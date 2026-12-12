# 06: Old Jobs expire

**What to build:**
- **The Preference:** a new number field in the search section, "Close Jobs not applied to after (days)", default
  30, range 7–365. Shared default in `config/settings.yaml`; the Candidate's change goes to their local settings as
  every Preference does.
- **The Run:** the monitor step closes every Job before submitting (Low fit, Review, Qualified, Ready, Blocked,
  Manual) whose posting date is older than the limit, with the reason "Expired".
  - A Job with no posting date is aged from when it was first found.
  - It runs whether or not the posting check is on.
  - The Run summary (CLI, board header, report) says how many expired.
- **Never expired:** a Job applied to, Unconfirmed, or already Closed.
- **Undo:** an expired Job can be moved back (reopen, ticket 04).
- **The posting check** also covers Manual Jobs.
- **Docs:** GLOSSARY Closed lists Expired; README mentions the Preference.

Design check (see spec): the Preferences field, a Closed row marked Expired, the Run summary in the header, light and
dark, 1366 and 390 wide.

See spec: Board moves (Solution: Old Jobs expire; Implementation Decisions: Expiry).

**Blocked by:** 05

**Status:** resolved

- [x] Preference field with default, range and help text
- [x] Seam 2: a Run closes old Jobs before submitting as Expired, counts them, and leaves Applications alone
- [x] Seam 2: a Job with no posting date ages from when it was found; liveness off still expires
- [x] Seam 2: Manual Jobs get the posting check
- [x] Seam 1: an expired Job reopens to its stage
- [x] Docs updated
- [x] Design check done

## Comments

- **The expiry step.** `App.expire()` runs right after evaluation in every Run, offline ones included, since it
  makes no network call. That is before rescoring and applying, so an expired Job is never applied to.
  - It closes Low fit, Review, Qualified, Ready, Blocked and Manual Jobs whose posting is older than
    `search.expire_after_days` (default 30, range 7–365). A Job with no posting date is aged from when it was found.
  - It goes through `Actions.close`, so the Job keeps its way back (put back, ticket 04).
- **Wording.** Notes `expired`; timeline "Closed: expired, posted N days ago" (or "found N days ago").
- **Summary.** Counted as `expired` in the Run's counts. The header adds "· N Jobs expired" and the daily report gets
  a line.
- **The posting check** now includes Manual Jobs.
- **Design check:** done in light and dark, at 1366 and 390 wide. Suite: 1159 passed.
