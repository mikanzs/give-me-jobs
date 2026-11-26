# 11: Edit application answers in the board

**What to build:** The Preferences page gains an Application answers section where the Candidate can fill in and
change every answer. Sensitive answers are clearly marked and never suggested. Everything is saved only to the
Candidate's personal answers file. See spec: Job board (Preferences).

**Blocked by:** 10 (Preferences page)

**Status:** resolved

- [x] Every Application answer field can be read and set; unknown stays unknown until the Candidate types a value
- [x] Sensitive fields are marked and have no default or suggestion
- [x] Saving writes only the personal answers file

## Comments

- Implemented in ticket commit 119dff0; merged into `spec/job-board` in merge commit 442f3f1.
