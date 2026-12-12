# 02: Each row knows where it can go

**What to build:**
- The move rules become one function that gives, for a row, the stages it can move to and, when there are none, the
  plain reason. POST /api/move refuses from it, and the board's data carries it per row (hidden rows included), so
  the two never disagree.
- While dragging, the stages the row can't go to are dimmed (stage list and phone chips) and refuse the drop: no
  request is sent. Allowed stages highlight as today.
- Move to lists only the allowed stages. A row that can't move shows the reason in place of the menu.
- No new moves yet (ticket 04): today's rules, exposed.

Design check (see spec): a row mid-drag with dimmed stages, and Move to on an open row, light and dark, 1366 and 390
wide.

See spec: Board moves (Solution: Each row knows where it can go; Implementation Decisions: One place for the move
rules).

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] One rules function; POST and the board's data both use it
- [ ] Seam 1 tests: the board's data lists exactly the stages POST accepts, for a row in every stage
- [ ] Dimmed stages during a drag; a drop on one sends nothing (browser test)
- [ ] Move to lists only allowed stages, or the reason (browser test)
- [ ] Design check done
