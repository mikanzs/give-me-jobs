# 04: A shorter expanded card

**What to build:**
- On an expanded card, "Move to" sits right under the scores, posting date and tags, before the reasons.
- The reasons show the two strongest strengths and the first lacking item, then "N more in the detail", a button that
  opens the detail window (as the corner button does). No "more" line when nothing is left out.
- The urgent lines (what a Needs you card needs, a due follow-up) and the time in the column stay.
- The detail window keeps the full breakdown, unchanged.
- Cards that have no Fit score explanation (e.g. after submitting) show no empty reasons block.

Design check (see spec): expanded cards in Qualified, Needs you and In process, light and dark, 1366 and 390 wide.

See spec: Board design (Cards and detail; Implementation Decisions).

**Blocked by:** 09

**Status:** resolved

- [x] "Move to" comes before the reasons
- [x] Two strengths and one lacking item at most, with "N more in the detail" opening the detail
- [x] The browser smoke test's expand and Move to steps still pass
- [x] Design check done

## Comments

- 2026-12-11: after 08 a card is a row in the departures list. Apply this ticket to the expanded row: "Move to"
  right under the scores and route, two strengths and the first lacking item, then "N more in the detail".
- 2026-12-11 (from 08 review): the expanded row shows the posting date twice ("Posted 2 weeks ago" in the row and "Posted 24 Nov 2026 · 2 weeks ago" below). Keep only one.
- Built in 29240b7, merged 3ec33ef. Full suite 995 passed. The sketch's second "Open the full detail" button was left
  out (the corner button does it).
