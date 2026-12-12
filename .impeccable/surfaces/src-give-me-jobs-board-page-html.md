---
version: 1
slug: "src-give-me-jobs-board-page-html"
primary_target: "src/give_me_jobs/board/page.html"
related_targets: []
---

# Job board (board/page.html)

Scope: the whole Job board page (Board, Latest search, Preferences, the card detail window). Mode: Operate.
Audience and task: see PRODUCT.md. The Candidate checks what Runs found, acts on what waits for them, and follows each
application to an outcome, on a laptop by day and at night and on a phone.
Constraints: one HTML page, no outside requests (system fonts only), light and dark both first-class, desktop and
phone both first-class, WCAG 2.1 AA, subtle motion only, never gamified, never hard to scan.

## Direction contract

THESIS: The board is an airport departures board for the Candidate's search: one yellow sign says the next decision,
and every Job is a row on its way to an outcome. It refuses the grey kanban of cards in columns.

OWN-WORLD: Signage yellow (#ffcc00) reserved for what to do next and the current stop, black type on it. Light: a white top bar with a hairline (the name in black beside a small yellow mark), off-white
ground, white rows and a white stage list. Dark: a black top bar with the name in yellow, near-black ground,
graphite rows, a black stage list, the same yellow. Black humanist system sans, heavy weights for names and numbers,
tabular figures. Rows are tickets: a route of stage chips (passed solid, current yellow, future dashed), a status chip,
a red CONFIRMED stamp only for an observed confirmation.

STORY: The Candidate sees at once the one thing that needs them, reads every open Job as a row with its Fit, ATS and
how far it has come, filters by stage from the list, runs a search with Run now, and opens a row for its reasons.

FIRST VIEWPORT: Top: the top bar (white in light, black in dark: name, Board / Latest search / Preferences, the Run status and Run now in yellow).
Under it, full width, the yellow next-decision band (pictogram, "Needs you: <company>", what to do, Open →); when
nothing waits, it says so plainly. Left: the stage list with counts (Before / After submitting), the selected stage in
yellow; it filters the list and takes dropped rows. Main: the departures list, grouped by stage, Needs you first, with
column heads Company, Role, Fit, ATS, Route, Status. Phone: the stage list becomes a scrolling chip row under the band.

FORM: Terminal Yellow signage fused with the Ticket Wallet's route legs and stamps and the Dense Modules' at-a-glance
counts, laid out as a departures list; reached by the user's steers across six rounds (assigned Balance & Statement,
gold, then the bolder register). seed: 212ce29fbf96b861

Signature move: each Job's route of stage chips, read across rows like departure statuses. Motion: a row's route chip
advances with a short slide when the Job moves; the next-decision band swaps its message with a quick fade; nothing
moves under reduced motion.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
