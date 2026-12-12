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

**Status:** resolved

- [x] One rules function; POST and the board's data both use it
- [x] Seam 1 tests: the board's data lists exactly the stages POST accepts, for a row in every stage
- [x] Dimmed stages during a drag; a drop on one sends nothing (browser test)
- [x] Move to lists only allowed stages, or the reason (browser test)
- [x] Design check done

## Comments

- **Rules:** `moves.where_to(row, where)` tries every stage against the same rules that refuse a POST, so the list
  and the refusals can't disagree. A parametrized seam-1 test checks every stage for seven kinds of row (63 moves).
- **The page:** while dragging, stages the row can go to are outlined and the rest dimmed (`can-take` /
  `cannot-take`). A drop on a dimmed stage sends nothing. A live refresh mid-drag keeps the marks.
- **Move to:** lists only allowed stages. A row with none shows the reason in place of the menu.
- **Design check:** done in light and dark, at 1366 and 390 wide, on the fictional demo. Suite: 1095 passed in 68 s.
