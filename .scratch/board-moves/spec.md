# Spec: Board moves — move Jobs freely, see why a move fails, clear out old Jobs

Status: ready-for-agent
Order: after board-design (merged into main, 7b15d87). One implementer at a time, tickets in number order.

## Problem Statement

The Job board is the Candidate's main screen, and moving rows between stages is how they tell the agent what
happened. Four things get in the way:
- **A refused move is easy to miss.** "Not moved: …" appears at the top of the list. With many open Jobs the
  Candidate drags a row far down the page, the message appears out of sight, and the row seems to have ignored them.
- **The board only shows that a move is refused after the drop.** While dragging, every stage looks like a valid
  target, and the Move to menu lists every stage, even ones the row can never go to.
- **Too few moves.** The Candidate can move a row only among Submitted, In process, Offer and Closed, from Unconfirmed
  or Manual into Submitted, and from before submitting into Closed. They can't:
  - pull a Low fit Job they like into the Review queue;
  - say "I'll apply on their site myself" for a Job the agent would handle;
  - hold a Qualified Job back so the agent doesn't apply to it yet;
  - undo a "not interested";
  - close an Offer as accepted or declined.
- **Old Jobs never leave.** A Job the Candidate hasn't applied to stays on the board until the posting check sees the
  posting taken down. That check skips Manual Jobs, and a posting can stay online long after it stopped being
  useful. The only way to remove a Job is to drag it to Closed and pick "Not interested", with no button, no
  confirmation and no undo.

Separately, **the test suite takes about 16 minutes**, which slows every ticket in this spec and every review after it.

## Solution

- **Faster tests first.** The suite runs in parallel, with a quick everyday command that skips the slow browser tests
  and a full command that runs everything. Each is documented in the README.
- **Each row knows where it can go.** The board's data says, for each row, which stages it can move to (or why it
  can't move). While dragging, the other stages are dimmed and refuse the drop. The Move to menu lists only the
  allowed stages, or says why the row can't move.
- **A floating notice in the corner.** The result of a move appears as a small floating notice, bottom-right on a
  laptop and along the bottom on a phone, always on screen whatever the scroll position. The row it is about is
  briefly outlined.
  - A refusal stays until the Candidate closes it (× or Esc).
  - A success such as "Moved Acme AI to Review · Undo" fades after a few seconds.
  - It is styled for both light and dark mode, and respects reduced motion.
- **More moves**, each one a plain decision by the Candidate:

  | From | To | Means |
  |---|---|---|
  | Low fit | Review | "Let me look at it anyway." The Candidate overrules the score. |
  | Qualified | Review | "Hold it, I want to look first." The agent won't prepare it or apply to it. |
  | Review (held from Qualified) | Qualified | "Release the hold." The agent handles it again. Through Undo only (ticket 07). |
  | Any stage before submitting (Low fit included) | Manual (in Needs you) | "I'll apply on their site myself." A Job already in Needs you uses the "I'll apply myself" button (ticket 07). |
  | Closed as Not interested or Expired | Back | Undo: the Job returns to the stage it left. |
  | Offer | Closed | Two new endings: "Offer accepted" and "Offer declined". |

  A stage the Candidate chose is kept when the scores are worked out again. The scores and explanations still update.
- **A "Not interested" button** on the open row and in the detail window, for any Job before submitting. It asks
  first, then closes the Job, and the notice offers Undo.
- **Old Jobs expire.** A new Preference, "Close Jobs not applied to after (days)", defaults to 30.
  - Each Run closes Jobs before submitting whose posting is older than that, with the reason "Expired". The Run's
    summary says how many it closed.
  - An expired Job can be moved back like a Not interested one.
  - The posting check also covers Manual Jobs.

## User Stories

1. As a contributor, I want the test suite to run in parallel, so that a full run takes a few minutes, not sixteen.
2. As a contributor, I want a quick test command that skips the browser tests, so that I can check a change in a
   minute or two while I work.
3. As a contributor, I want the full command, browser tests included, documented next to the quick one, so that I
   know which to run before a merge.
4. As a contributor, I want the slowest tests listed at the end of a run, so that I can see when one gets slow.
5. As a contributor, I want the parallel run to give the same results as the serial run, so that I can trust it.
6. As the Candidate, I want the stages a row can't go to dimmed while I drag it, so that I see where it can go before
   I drop it.
7. As the Candidate, I want a drop on a dimmed stage to do nothing, so that I'm not shown an error for something the
   board already told me.
8. As the Candidate, I want the Move to menu to list only the stages a row can go to, so that I don't pick one that
   will be refused.
9. As the Candidate, I want a row that can't move at all to say why in place of the Move to menu, so that I'm not
   left wondering.
10. As the Candidate, I want the result of a move shown in a notice in the corner, so that I see it wherever I
    scrolled to.
11. As the Candidate, I want a refused move's notice to stay until I close it, so that I have time to read the reason.
12. As the Candidate, I want to close the notice with × or Esc, so that it never blocks the board.
13. As the Candidate, I want a successful move's notice to fade on its own, so that I don't have to dismiss good news.
14. As the Candidate, I want the notice to stay while my pointer or focus is on it, so that it doesn't vanish while I
    reach for Undo.
15. As the Candidate, I want the row a notice is about outlined for a moment, so that I can tell which Job it means.
16. As the Candidate on a phone, I want the notice along the bottom of the screen, within reach of my thumb, without
    covering the Run status.
17. As the Candidate using a screen reader, I want a refusal announced right away and a success announced politely,
    so that I hear the result of my move.
18. As the Candidate who prefers reduced motion, I want the notice to appear without sliding, so that nothing moves
    on its own.
19. As the Candidate working at night, I want the notice styled for dark mode, so that it reads well in the dark
    theme.
20. As the Candidate, I want several notices in a row to stack, the newest nearest the corner, without covering more
    than a small part of the board, so that quick moves don't lose a message.
21. As the Candidate, I want to move a Low fit Job into Review, so that I can rescue a Job the score misjudged.
22. As the Candidate, I want to move a Qualified Job into Review, so that the agent doesn't prepare it or apply to it
    before I've looked.
23. As the Candidate, I want to move a Job I held back into Qualified again, so that the agent handles it as before.
24. As the Candidate, I want to move any Job I haven't applied to into Manual, so that I can apply on the employer's
    site myself and the agent leaves it alone.
25. As the Candidate, I want a Job I placed in Review or Manual to stay there after my Fact bank or Preferences change,
    so that a new score never undoes my decision.
26. As the Candidate, I want the scores of a Job I placed to keep updating, so that I still see how well it fits.
27. As the Candidate, I want a Job filtered out on Eligibility to stay where it is, so that the board never invites me
    to apply to a role I can't take.
28. As the Candidate, I want to move a Job I closed as Not interested back out of Closed, so that a misclick is never
    final.
29. As the Candidate, I want an undone Job to return to the stage it was in, so that I don't have to sort it again.
30. As the Candidate, I want a Job closed because its posting was taken down to stay closed, so that I'm not offered a
    posting that no longer exists.
31. As the Candidate, I want to close an Offer as accepted or declined, so that the board and the reports say how my
    search ended.
32. As the Candidate, I want the weekly report and `gmj status` to know the two new endings, so that the board and the
    terminal never disagree.
33. As the Candidate, I want a "Not interested" button on the open row and in the detail window, so that I can remove
    a Job without dragging it.
34. As the Candidate, I want to confirm before a Job is closed as Not interested, so that one stray click doesn't
    remove it.
35. As the Candidate, I want an Undo in the notice after closing a Job, so that I can take it back at once.
36. As the Candidate on a phone, I want the Not interested button within reach on the open row, so that I can clear
    Jobs without the Move to menu.
37. As the Candidate, I want Jobs I haven't applied to closed automatically once their posting is older than a limit I
    set, so that the board stays current.
38. As the Candidate, I want that limit in Preferences, with a sensible default, so that I can make it longer or
    shorter.
39. As the Candidate, I want an expired Job marked "Expired" in Closed, so that I can tell it apart from one I
    dismissed or one taken down.
40. As the Candidate, I want the Run's summary to say how many Jobs expired, so that the board shrinking is never a
    surprise.
41. As the Candidate, I want to move an expired Job back, so that I can still apply if the posting is open.
42. As the Candidate, I want Jobs I've applied to never to expire, so that my Applications stay tracked whatever their
    age.
43. As the Candidate, I want Manual Jobs checked for a taken-down posting like the others, so that they don't linger
    after the employer closes them.
44. As the Candidate, I want every move I make recorded in the Job's history, so that the detail window's route and
    `gmj show` say when and why it moved.
45. As the Candidate using the keyboard, I want every new move available from the Move to menu, so that I never need
    to drag.

## Implementation Decisions

- **One place for the move rules.** The board's move module already holds the rules that refuse a move. They become
  one function that gives, for a row, the stages it can go to and, when there are none, the plain reason. The refusal
  on POST and the list in the board's data both come from it, so they can never disagree.
- **The board's data gains, per row, the stages it can move to and the reason it can't** (null when it can). Hidden
  rows (Low fit) carry the list too, because they can now move. The page uses it for the drag (dimmed stages, drop
  refused with no request sent), for Move to, and for the Not interested button (shown only when Closed is allowed as
  Not interested).
- **Where the Candidate placed a Job.** The Job gets one new nullable field recording that the Candidate chose its
  stage, added the way the tracker already adds columns to existing databases. Evaluating a Job again (the Run, `gmj
  rescore`) keeps a Job the Candidate placed in its stage and updates only its scores and explanations, like Jobs
  past Qualified are kept today. It is cleared when the agent moves the Job on (Ready, applied) or the Job closes.
  Release (Review held from Qualified → Qualified) clears it too.
- **The Eligibility recheck leaves a placed Job's stage alone,** unless the recheck now finds it INELIGIBLE. In that
  case it is filtered out as today: the Candidate never applies to a role they can't take.
- **New Candidate actions,** next to dismiss and record status (the same operations `gmj` uses, so the board, the CLI
  and the reports agree):
  - **review:** Low fit or Qualified → Review, placed by the Candidate.
  - **release:** a held Review → Qualified.
  - **apply myself:** any stage before submitting → Manual, placed by the Candidate, with a note saying the Candidate
    applies on the employer's site.
  - **reopen:** Closed as Not interested or Expired → the stage it left.

  Each records an event in the Job's history. A closing records the stage it left, so reopen can return there. A
  Closed Job without that record, or closed because its posting was taken down, refuses to reopen with a plain reason.
- **Moves that stay refused:**
  - into Ready, Unconfirmed, or Needs you as a Blocked Job: each reflects a fact, so only the agent sets them;
  - into Qualified, except releasing a hold: the agent's apply guards (Fit score, Eligibility) stay the agent's;
  - anything out of Filtered out or not yet scored;
  - anything from Submitted or later back to before submitting: never apply twice.
- **Review leaves by Manual or Closed.** A Job that came into Review on its own score can't be moved to Qualified.
  That move would leave it waiting on guards it fails. (Decided with the Candidate.)
- **Two new endings,** "Offer accepted" and "Offer declined", are added to the statuses a sent Application can end
  with. They are allowed only from Offer, and are known to `gmj status`, the weekly report, the board's route (Closed
  stop) and the GLOSSARY's Closed entry.
- **The corner notice** replaces the notice at the top of the list:
  - **Placement:** fixed bottom-right on wide screens, a full-width strip along the bottom on phones. It never
    covers the header or the Run status. At most three stack; the oldest goes first.
  - **Errors:** role=alert, stay until closed with × or Esc.
  - **Successes:** role=status, fade after about 6 seconds, paused while hovered or focused. A success of a
    before-submitting move carries Undo, which puts the Job back through the same move endpoint. For a Job the
    Candidate moved (held, rescued, taken as Manual), Undo is the only way back (the Candidate's decision,
    2026-12-12, ticket 07); a closed Job can still be moved back from Closed.
  - **Moves after submitting** (Responses, Offers, endings) have no Undo: the Candidate moves the row again, which
    keeps the Application's history honest.
  - **Style:** follows DESIGN.md (Ink Edge, Flat Rows, no shadow-heavy card; yellow is reserved for the next action,
    so the notice stays neutral, with the warn tones for a refusal), in light and dark mode.
  - **Motion:** a short fade or rise, none under reduced motion.
- **Not interested button:** on the open row and in the detail window. It opens the board's existing question dialog
  with "Close <company> – <role>? It won't be applied to. You can undo this from Closed." and two buttons, [Close it]
  and [Keep it]. It sends the same move the drop to Closed sends, with "not interested" already chosen.
- **Expiry:**
  - **Preference:** a new number field in the search section, "Close Jobs not applied to after (days)", default 30,
    range 7–365.
  - **The Run's monitor step** closes every Job before submitting (Low fit, Review, Qualified, Ready, Blocked,
    Manual) whose posting date is older than the limit, with the reason "Expired", and counts them in the Run
    summary. A Job with no posting date is aged from when it was first found.
  - **It runs whether or not the posting check is on.**
  - **The posting check's stage list gains Manual.**

## Testing Decisions

- **A good test drives the app from outside,** as the Candidate or the page does, and asserts what the Candidate then
  sees or what the CLI and the reports then say. It never asserts private functions, the field the placement is
  stored in, or CSS. Tests use the fictional example candidate only.
- **Seam 1, the board's JSON interface** (in-process server, a client posting as the page does), as the existing board
  move tests do. It covers:
  - every new move and its refusals;
  - the allowed-stages list in the board's data, and that it agrees with what POST accepts;
  - Not interested and Undo (the reverse move);
  - reopen from Not interested and Expired, and its refusal for a taken-down posting;
  - the two Offer endings, then `gmj show`, `gmj status` and the weekly report.
- **Seam 2, a Run in-process,** as the existing pipeline and liveness tests do:
  - expiry closes old Jobs before submitting and never touches applied ones;
  - the summary count;
  - rescoring keeps a placed Job's stage while changing its score;
  - the Eligibility recheck keeps a placed Job unless it becomes INELIGIBLE;
  - Manual Jobs get the posting check.
- **Seam 3, the Playwright board test,** as the existing board browser tests do, kept to the few behaviours only a
  browser shows:
  - stages dimmed while dragging and a drop on one sends nothing;
  - Move to lists only allowed stages;
  - the corner notice in view after a refused move at the bottom of a long list, closed with Esc;
  - Undo from the notice;
  - the Not interested confirmation;
  - light and dark, wide and phone width.
  These are marked as browser tests, so the quick command skips them.
- **Test speed (ticket 01)** is checked by timing, not by a test: record the full and quick wall-clock times before
  and after in the ticket.
- **Design check (as in board-design):** screenshots of the board while dragging, the notice (refusal and success
  with Undo), the Not interested confirmation, and the Preferences field, in light and dark, 1366 and 390 wide, with
  fictional data only.

## Out of Scope

- Searching LinkedIn or the web through a search engine (idea 4). Not built here: scraping a search engine runs into
  CAPTCHAs, and Google's search API closes on 1 January 2027. LinkedIn job alerts, which the app already reads, stay
  the way to get LinkedIn Jobs. Search links on the board, or a Brave Search source pointed at company job boards,
  can be specced later.
- Overriding the apply guards (moving a Review Job into Qualified).
- A reason picker for Not interested (salary, location, company), or using dismissals to tune the Fit score.
- Moving Jobs out of Filtered out.
- Undo for moves after submitting.
- Other messages on the page (Run now, Preferences and Application answers saves) keep their own inline messages.
- The CONFIRMED stamp for "I applied myself on their site", still the Candidate's open question.

## Further Notes

- Builds on board-design's world: read DESIGN.md and `.impeccable/surfaces/` before any page change, and treat dark
  mode as first-class in every screenshot review.
- The Candidate's hard rules still bind: never apply twice, "Submitted" only with an observed confirmation, and
  Eligibility-filtered Jobs are never applied to.
- Implementers never read or copy `profile/`, `CLAUDE.local.md`, `.env`, `data/` or `config/settings.local.yaml`.
- Update GLOSSARY (Closed gains Expired and the two Offer endings, Manual gains "the candidate chose to apply
  personally", Review queue gains "or a Job the candidate held back or rescued") and the README's board section.
