# 06: Detail polish and a final pass

**What to build:**
- In the detail window, a quote from the posting is shown once. When a location tag's evidence is already quoted
  under Eligibility, the tag points to it instead of quoting it again (card-glance still holds: each tag's evidence is
  reachable).
- A final polish pass (Impeccable `polish`) over every view: board, expanded card, detail, Latest search, Preferences.
  Fix spacing, alignment, states and copy that read inconsistently after 01-05. No new features.
- Run the Impeccable detector on `board/page.html` and fix or justify each finding.

Design check (see spec): all five views, light and dark, 1366 and 390 wide.

See spec: Board design (Cards and detail; Testing Decisions).

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] No posting quote shown twice in the detail
- [ ] Detector clean or each finding justified in the ticket's Comments
- [ ] Design check done on all five views

## Comments

- 2026-12-11 (from the 04 and 09 reviews), also do:
  - "N more in the detail" counts the hidden top items (the explanation keeps the top 3 strengths and 3 lacking), but
    the detail lists a breakdown by component, so those items cannot be found there by name. Make the two agree: list
    the top strengths and lacking items in the detail, or word the link as the breakdown it opens, with no number.
  - A Closed Job's current stop shows in yellow, which reads as "act now". Use a neutral solid stop for Closed (on rows,
    Latest search and the detail), keeping yellow for what to do next.
  - (from the 05 review) On phones the closed Apply mode select cuts its text ("Dry run: fill in the forms and capture
    them, n…"), hiding what the mode does (never submit). Show the chosen mode's meaning in full under the select (or
    use shorter option labels with the explanation as help text), at 390 wide, light and dark.
