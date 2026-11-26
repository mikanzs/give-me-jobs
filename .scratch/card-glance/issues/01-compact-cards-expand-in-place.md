# 01: Compact cards that expand in place

**What to build:**
- Board cards are compact by default. They show:
  - company and title;
  - the Fit score and the ATS match, as today;
  - the urgent lines: what a Needs you card needs, and a follow-up that is due.
- Clicking a card expands it in place to show everything cards show today. A second click collapses it.
- A button in the card's top corner opens the full card detail window.
- Expanded cards stay expanded across live refreshes.
- Keyboard: Enter or Space toggles the card; Enter on the corner button opens the detail.
- Dragging works as before.
- Leave room in the compact layout for the posting date (03) and the location tags (04). Their slots may be empty for
  now.

Design check (see spec): compact, expanded and the full detail window, light and dark, 1366×768 and about 800 px wide.
Readable and visually appealing; fix what fails, including in the existing detail window.

See spec: Card at a glance (Compact and expanded cards; Design check).

**Blocked by:** none

**Status:** resolved

- [x] Cards start compact, and show the urgent lines when they apply
- [x] Click expands, a second click collapses, and the corner button opens the detail without toggling the card
- [x] An expanded card stays expanded across a live refresh
- [x] Keyboard toggles and opens the detail; the button has an accessible name
- [x] The smoke test covers expand, collapse, the corner button and a refresh
- [x] Design check done on all three views, both themes and both widths

## Comments

- Implemented in ticket commit fe94735; merged into `spec/card-glance` in merge commit dfe66f9. Suite 721 passed.
  Design check reviewed by the orchestrator (light/dark, 1366/800, compact/expanded/detail).
