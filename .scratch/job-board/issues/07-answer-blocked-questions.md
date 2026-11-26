# 07: Answer blocked questions on the card

**What to build:** A Blocked Job's card detail lists its Pending questions. The Candidate can:
- answer each one in place;
- choose to reuse the answer in other applications;
- see sensitive questions (work authorization, compensation, relocation, nationality and the like) clearly marked and
  never pre-filled.

Once the last question is answered, the Job leaves Blocked. See spec: Job board (Pending questions).

**Blocked by:** 01 (Shared actions), 05 (Card detail)

**Status:** resolved

- [x] Answering through the board equals answering through `gmj answer`, including the reuse option
- [x] Sensitive questions are flagged and have no suggested value
- [x] Answering the last open question returns the Job to Qualified

## Comments

- Implemented in ticket commit 7aa32df; merged into `spec/job-board` in merge commit d67c6a2.
