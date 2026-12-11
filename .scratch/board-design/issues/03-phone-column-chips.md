# 03: Column chips on phones

**What to build:**
- Below the narrow breakpoint where one column shows at a time, each group (Before submitting, After submitting)
  gets a row of chips above its columns: each column's name and card count ("Qualified 2").
- Tapping a chip scrolls its column into view (the existing snap stays).
- The chip of the column in view is marked (`aria-current="true"` and a visible style), and follows sideways
  scrolling.
- The chip row scrolls sideways itself when it doesn't fit; it never makes the page scroll sideways.
- Chips are buttons: 44px targets, keyboard focus visible. Wide screens don't show them.
- Counts update with live refresh.

Design check (see spec): the board at 390 wide (and about 600 wide), light and dark; a column reached by chip.

See spec: Board design (Phones; Implementation Decisions).

**Blocked by:** 02

**Status:** wontfix

- [ ] Chips with counts on narrow screens only, one row per group
- [ ] A tap or Enter scrolls to the column; the chip in view is marked while scrolling
- [ ] No sideways page scroll at 390 wide
- [ ] Design check done

## Comments

- Superseded by 08 (2026-12-11): the new look replaces columns with a departures list, and on phones its stage
  list becomes a sideways chip row with counts, which is what this ticket asked for.
