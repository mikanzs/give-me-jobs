# 01: A one-line Finish setup

**What to build:**
- Finish setup shows as one line above the columns:
  - how many required steps are left, and the next one by name, with its fix button (e.g. "Schedule in Preferences");
  - steps not checked yet, said apart ("1 not checked yet"), never added to "left";
  - "Show steps" opens the full list as it is today; "Hide steps" closes it;
  - "Check again" stays on the line.
- Open or closed stays as it was across live refreshes (for the page's life, like expanded cards).
- When no required step is left, the line goes away, as the box does today. Optional steps never keep it.
- The headline's numbers always match the marks in the list.

Design check (see spec): the board's first screen with the line closed and open, light and dark, 1366 and 390 wide.
Cards must start on the first screen at 1366×768 with the line closed.

See spec: Board design (Finish setup; Implementation Decisions).

**Blocked by:** none

**Status:** ready-for-agent

- [ ] One line with steps left, the next step and its fix button; not-checked steps said apart
- [ ] Show steps / Hide steps work by mouse and keyboard (`aria-expanded`), and survive a live refresh
- [ ] The line goes away when no required step is left
- [ ] `checklist.py` tests cover the counts (left, not checked, optional) and the next step
- [ ] The browser smoke test opens and closes the steps
- [ ] Design check done
