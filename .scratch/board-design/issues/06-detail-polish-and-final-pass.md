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

**Status:** resolved

- [x] No posting quote shown twice in the detail
- [x] Detector clean or each finding justified in the ticket's Comments
- [x] Design check done on all five views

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
- 2026-12-12 (implementer): built on `ticket/board-design-06`.
  - Quote once: a location tag resting on words already quoted under Eligibility carries `quoted` (that quote's
    place) instead of `evidence`; the detail shows the tags with "From the posting's words quoted above", a link
    that scrolls to and focuses that quote. Tags with their own words still quote them.
  - "N more in the detail": the detail gains "Why N" (every strength and lacking item of the explanation, by name,
    the same items the row counts), before the breakdown; the button opens the detail at it, heading under the
    sticky header.
  - Closed stop: route state `closed` (rows, Latest search, detail), drawn as a solid-bordered neutral chip and
    mark; yellow stays for the current stop of open Jobs.
  - Apply mode: the select shows "Dry run", "Assisted", "Auto"; the chosen mode's meaning is shown in full under it
    (updates on change, `aria-describedby`). Stored values unchanged. A refused mode now reads "choose one of Dry
    run, Assisted or Auto."
  - Polish: Latest search's Run select said "…11 ne" at 390: options now say when and what was found, with the
    chosen Run's mode and status beside (under, on phones). The Preferences index marked "Secrets" after a click on
    "Board view" at the page's end: the clicked section stays marked. "Answers to specific questions" and
    "Licences and certifications" were printed twice (group heading and legend): the legend is kept for screen
    readers only. Detail +/− markers now as bold as on the expanded row.
  - Detector: 0 anti-patterns. 3 advisory `gpt-thin-border-wide-shadow` notes on `#ask`, `#run-ask` and `#detail`:
    justified, they are three modal dialogs (one open at a time, each one floating panel over a backdrop), not a row
    of cards; `#detail` has no border.
- Built in 648acff, merged 2bfe8e5. Full suite 1002 passed.
