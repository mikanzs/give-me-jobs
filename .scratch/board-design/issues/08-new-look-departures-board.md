# 08: The new look: the board as a departures list

**What to build:**
The Board view in the new visual world the user chose (Impeccable direction round, 2026-12-11): airport signage
yellow, a next-decision band, a stage list that filters, and every Job as a row with its route of stages.
- **The world:** replace the page's colour and component tokens with the direction's: signage yellow reserved for what
  to do next and the current stop; light (a white top bar with a hairline and the name in black beside a small yellow
  mark, off-white ground, white rows, white stage list) and dark (a black top bar with the name in yellow, near-black ground, graphite rows, black stage list, same yellow), following the computer's
  setting. System sans, heavy weights for names and numbers, tabular figures. Text on yellow is always black. Every
  pair passes 4.5:1 in both schemes.
- **Top bar:** the name, Board / Latest search / Preferences, the Run status and Run now (ticket 02's behaviour,
  restyled; its states stay).
- **Next-decision band** (full width, yellow): the first thing that needs the Candidate (a Needs you Job: company and
  what it needs, with Open → opening its detail). When several wait, it names the first and says how many more. When
  nothing waits, it says so plainly in a quieter form. The one-line Finish setup (ticket 01) sits just under it while
  setup isn't done.
- **Stage list** (left): Before submitting (All open, Qualified, Review, Ready, Needs you) and After submitting
  (Unconfirmed, Submitted, In process, Offer, Closed), each with its count; the selected one in yellow; it filters the
  list. Dropping a row on a stage moves the Job there (same questions as today's drop); "Move to" on an opened row does
  the same by keyboard and touch. The hidden/low-fit Jobs stay reachable ("Not on the board").
- **Departures list** (main): grouped by stage, Needs you first, column heads Company, Role, Fit, ATS, Route, Status.
  A row: company, role and age, Fit (coloured by chance, word kept in text), ATS, the route of stage chips (passed
  solid, current yellow, future dashed, so colour is never the only signal), a status chip; a red CONFIRMED stamp only
  where a confirmation was observed. Clicking a row (a real button) expands it in place; the corner action opens the
  detail. Sort order and hidden stages from Preferences still apply.
- **Phone (narrow):** the stage list becomes a sideways-scrolling chip row under the band (replaces ticket 03); rows
  stack company, role, scores and route; 44px targets; no sideways page scroll.
- **Motion:** subtle only: the band's message fades when it changes; a row's current chip slides when the Job moves;
  nothing moves under reduced motion.
- Every behaviour of today's board stays: live refresh, expanded rows across refreshes, keyboard paths, the corner
  detail, drag and Move to with their questions, the hidden toggle.

The approved sketches (fictional data) are the composition to match, not pixel law:
`.impeccable/mocks/decision/f-departures-v3-light.html` and `f-departures-v3-dark.html` in the main checkout
(git-ignored, so not in worktrees: read them from the main checkout).
The direction contract is in `.impeccable/surfaces/src-give-me-jobs-board-page-html.md`: read it before building.
Never copy the contract into the page.

Design check (see spec): the board with fictional data, light and dark, 1366 and 390 wide; a row expanded; a drop on a
stage; nothing waiting; several waiting. Run the Impeccable detector on the page.

See spec: Board design (Solution; Implementation Decisions) and the direction contract.

**Blocked by:** 02

**Status:** resolved

- [x] New tokens and the world in light and dark; every text pair 4.5:1 or better
- [x] Top bar, next-decision band (one, several, none waiting), stage list filter with counts
- [x] Departures list grouped by stage, with the route chips and status; rows expand and open the detail
- [x] Drop on a stage and Move to move a Job, with the same questions as before
- [x] Phone: the stage chip row, stacked rows, no sideways scroll
- [x] Subtle motion with a reduced-motion fallback
- [x] Existing board tests pass, updated where the markup changed; the browser smoke test covers filter and move
- [x] Design check done; detector findings fixed or justified

## Comments

- Built in 2d64613 and 1492e49 (compact phone header after review), merged 0301f83. Full suite 988 passed.
  Decisions: "All open" includes Jobs after submitting; the route has five stops; Preferences labels "Stages" and
  "Sort Jobs by". Open: a long Run status on phones was not shot.
