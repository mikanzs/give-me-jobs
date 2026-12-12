# 05: A "Not interested" button, with a confirmation and Undo

**What to build:**
- **Where:** a "Not interested" button on the open row and in the detail window, for any Job the allowed-stages list
  lets close as not interested (before submitting, Low fit included).
- **Confirmation:** it opens the board's existing question dialog: "Close <company> – <role>? It won't be applied
  to. You can undo this from Closed." with [Close it] and [Keep it]. Esc and [Keep it] change nothing.
- **Effect:** [Close it] sends the same move a drop on Closed sends, with "not interested" already chosen. The corner
  notice says so, with Undo (reopen).
- **Visual weight:** a quiet secondary button, not the yellow next action. It fits the open row's three blocks
  without making the row taller on a phone.

Design check (see spec): the open row with the button, the confirmation, the notice with Undo, the detail window,
light and dark, 1366 and 390 wide.

See spec: Board moves (Solution: A "Not interested" button; Implementation Decisions: Not interested button).

**Blocked by:** 04

**Status:** resolved

- [x] Button on the open row and in the detail, only where allowed
- [x] Confirmation with Close it / Keep it; Esc keeps it
- [x] Seam 1: the button's request closes the Job as not interested; reopen brings it back
- [x] Browser test: confirm, then Undo from the notice
- [x] Design check done

## Comments

- **Where it shows:** a quiet "Not interested" button closes the Job after the `#drop-ask` confirmation (Close it /
  Keep it; Esc keeps it). It appears at the end of the open row's Move to block, and under the detail window's links.
  It shows only where the row's `moves` include Closed before submitting, so sent Jobs (record Withdrawn) have none.
- **What it sends:** the same move a drop on Closed sends, with `ended: not_interested`. Closing from the detail also
  closes the detail. The notice offers Undo (ticket 04's put back).
- **Seam 1** is the move request, already covered by ticket 04's reopen test. The browser test covers asking, Esc,
  Keep it, Close it, Undo, and the detail's button.
- **Design check:** done in light and dark, at 1366 and 390 wide. Suite: 1154 passed.
