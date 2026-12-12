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

**Status:** ready-for-agent

- [ ] Preference field with default, range and help text
- [ ] Seam 2: a Run closes old Jobs before submitting as Expired, counts them, and leaves Applications alone
- [ ] Seam 2: a Job with no posting date ages from when it was found; liveness off still expires
- [ ] Seam 2: Manual Jobs get the posting check
- [ ] Seam 1: an expired Job reopens to its stage
- [ ] Docs updated
- [ ] Design check done
