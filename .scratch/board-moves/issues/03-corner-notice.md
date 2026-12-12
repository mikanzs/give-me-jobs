# 03: The result of a move in a notice in the corner

**What to build:**
- **Replaces the notice at the top of the list:** the result of a move appears in a floating notice, bottom-right
  on wide screens and a full-width strip along the bottom on phones. It never covers the header or the Run status.
  At most three stack, the newest nearest the corner.
- **A refusal** (role=alert) stays until closed with × or Esc.
- **A success** (role=status), e.g. "Moved Acme AI to Submitted", fades after about 6 seconds, paused while hovered
  or focused.
- **The row** the notice is about is outlined for a moment.
- **Style:** neutral surface with the Ink Edge; warn tones for a refusal; no yellow (DESIGN.md: yellow is the next
  action). Light and dark.
- **Motion:** a short fade or rise; none under reduced motion.
- **Undo:** the notice supports an optional Undo action, used from ticket 04 on. It needs no endpoint of its own:
  Undo sends the reverse move.

Design check (see spec): a refusal after dragging a row at the bottom of a long list (the notice in view), a success,
three stacked, light and dark, 1366 and 390 wide.

See spec: Board moves (Solution: A floating notice in the corner; Implementation Decisions: The corner notice).

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Notice in the corner (wide) and along the bottom (phone), in view at any scroll position
- [ ] Refusal stays until × or Esc; success fades, paused on hover and focus
- [ ] The row it is about is outlined; screen readers hear it (alert / status)
- [ ] Reduced motion respected; light and dark styled
- [ ] Browser test: a refused move at the bottom of a long list shows the notice in view, Esc closes it
- [ ] Design check done
