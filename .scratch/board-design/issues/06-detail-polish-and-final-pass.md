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
