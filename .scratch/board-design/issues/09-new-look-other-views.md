# 09: The new look for the detail window, Latest search and Preferences

**What to build:**
Carry ticket 08's world (tokens, type, yellow only for what to do next, light and dark) to every other view, keeping
their content and behaviour:
- **The detail window:** a header like a ticket (company, role, location tags, Fit / ATS / Verdict boxes); the Job's
  route of stages shown large with the date it reached each one, like a statement (from the events the tracker already
  has); then Eligibility, the Fit score breakdown, files and actions as today. Its own Move to and questions stay.
- **Latest search:** the ranked rows in the same departures-row form (Fit, ATS, route where it has one, why filtered
  out for the rest); the Run picker restyled.
- **Preferences:** sections, fields and Save restyled in the world (fields stay standard inputs); the section index
  as a stage-list-like rail on wide screens.
- **Finish setup line and the Run header states** (tickets 01, 02) checked in the new world.

See ticket 08 for the sketches and the direction contract.

Design check (see spec): the detail window, Latest search (with and without a Run) and Preferences top, light and dark,
1366 and 390 wide.

**Blocked by:** 08

**Status:** resolved

- [x] The detail window with the ticket header and the dated route
- [x] Latest search and Preferences in the new world, light and dark
- [x] Existing tests pass, updated where the markup changed
- [x] Design check done

## Comments

- Built in 15058a9, merged 232132e. Full suite 994 passed. Decisions: the detail header uses the top bar colours
  (white in light, black in dark), not yellow, which stays for what to do next; the detail never had Move to, so none
  was added; Jobs not on the board show no route. Open for the user: a Closed Job's current stop shows in yellow.
