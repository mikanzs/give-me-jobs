# 08: Cover letter approval

**What to build:** A prepared Cover letter is a **draft** until the Candidate approves it. A Job with a draft sits in
Needs you with the reason "approve the cover letter" and reaches Ready only once the letter is approved, not needed,
or dropped.

In the card the Candidate can:
- read the letter;
- approve it;
- ask for a rewrite, optionally with guidance (through the same fabrication guard);
- drop it, only when the form doesn't require one.

A required letter that can't be written sends the Job to Blocked. Dry run may use a draft; assisted and auto never
submit one. CLI commands offer approve, rewrite and drop too. See spec: Job board (Cover letter states).

**Blocked by:** 05 (Card detail)

**Status:** resolved

- [x] The letter states are: not needed, draft, approved, dropped, required-but-missing; prepare produces a draft
- [x] Assisted and auto apply refuse to submit with a draft; dry run proceeds
- [x] Approve moves the Job to Ready; rewrite regenerates through the guard, with optional guidance; drop is refused when the letter is required
- [x] The same operations are available as CLI commands

## Comments

- Implemented in ticket commit 7d63907; merged into `spec/job-board` in merge commit 5e3d173.
