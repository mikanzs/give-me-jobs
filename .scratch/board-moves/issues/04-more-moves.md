# 04: More moves, and a stage the Candidate chose stays

**What to build:**
- **New Candidate actions** (the same operations the CLI uses), each recording an event in the Job's history:
  - **review:** Low fit or Qualified → Review;
  - **release:** a Review Job the Candidate held back from Qualified → Qualified;
  - **apply myself:** any stage before submitting (Low fit included) → Manual;
  - **reopen:** Closed as Not interested or Expired → the stage it left.
- **Two new endings** from Offer → Closed: "Offer accepted" and "Offer declined". `gmj status`, the weekly report, the
  board's route and the detail window know them.
- **A Job the Candidate placed** (Review, Manual) keeps its stage when the scores are worked out again (Run, `gmj
  rescore`); its scores and explanations still update.
  - The Eligibility recheck leaves it alone unless it is now INELIGIBLE: then it is filtered out as today.
  - Release, the agent moving it on, or closing it clears the placement.
- **Every closing records the stage it left.** Reopen refuses, with a plain reason, a Job closed because its posting
  was taken down, or one closed before this record existed.
- **The allowed-stages function (ticket 02)** gains these moves, so drag, Move to and POST all follow.
- **The corner notice (ticket 03)** offers Undo on a successful move before submitting (the reverse move). Moves after
  submitting have none.
- **Still refused:**
  - into Ready, Unconfirmed, or Blocked;
  - into Qualified, except release;
  - out of Filtered out or not yet scored;
  - from Submitted or later back to before submitting.
- **GLOSSARY:** Review queue, Manual and Closed updated (see spec Further Notes).

Design check (see spec): Move to on a Low fit row and on an Offer row, the notice with Undo, the detail window's route
for an accepted Offer, light and dark, 1366 and 390 wide.

See spec: Board moves (Solution: More moves; Implementation Decisions: Where the Candidate placed a Job, New
Candidate actions, Moves that stay refused, Two new endings).

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] Seam 1: each new move, its event, and the rows' allowed stages afterwards
- [ ] Seam 1: refusals (Qualified from plain Review, Filtered out, back from Submitted, reopen of a taken-down posting)
- [ ] Seam 1: Offer accepted / declined, then `gmj show`, `gmj status` and the weekly report
- [ ] Seam 2: rescoring and the Eligibility recheck keep a placed Job's stage (and filter it if INELIGIBLE)
- [ ] Undo in the notice (browser test)
- [ ] GLOSSARY and README board section updated
- [ ] Design check done
