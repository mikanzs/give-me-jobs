# Spec: Board design — a board you can run and read at a glance

Status: ready-for-agent
Order: after eligibility-fixes; builds on the Impeccable audit fixes already on `spec/board-design` (d6ed8e9)
Audit: `.impeccable/audit/` (local only, git-ignored): 14/20 before d6ed8e9, every finding fixed except the Finish setup
box.

## Problem Statement

The Job board is the Candidate's main screen, and it is meant for job seekers who don't use a terminal. Three things
still get in the way:
- **The board can't start a Run.** A Run only happens on the schedule or with `gmj run-daily` in a terminal. The header
  only says "No Run yet" or when the last Run happened.
- **The first screen goes to setup.** The Finish setup box lists every step, done ones included, and fills the first
  screen. Its count also disagrees with its marks: it says "2 steps are left" over one To do and one Not checked.
- **Rough edges seen in the screenshots:**
  - On a phone only one column shows, with no hint that the others exist.
  - The expanded card repeats the whole score breakdown that the detail window already has, and pushes "Move to" to
    the bottom.
  - The Companies to watch inputs in Preferences are unstyled.
  - The detail window shows the posting's location quote twice.
- **Application answers are hard to fill in, and the counts mislead.** The form is one 3,300px column with one Save at
  the bottom, the same sensitive note under nine fields, free text where the choices are fixed, and no sign of what is
  still empty. Six answers an answers file can hold (pronouns, CNPJ, EOR, travel, minimum and target compensation) are
  read by nothing, yet `gmj doctor` and Finish setup list them as missing.

## Solution

- **Run now.** A "Run now" button in the board's header starts a Run, the same Run as `gmj run-daily`. While it runs,
  the header says so; afterwards it shows when the last Run happened, in this computer's local time, and how it ended.
  Only one Run runs at a time, whoever started it.
- **A one-line Finish setup.** The box becomes one line: how many steps are left and the next one, with "Show steps"
  to open the full list and "Check again". When nothing required is left it goes away, as today.
- **Phone columns.** Above the columns on narrow screens, a row of column chips with their card counts jumps to a
  column and shows which one is in view.
- **A shorter expanded card.** "Move to" sits right under the scores and tags. The card shows the two strongest
  reasons and the first lacking item, then "N more in the detail".
- **Preferences polish.** Every field looks the same, the Companies to watch table works on a phone, and the section
  index works on a phone.
- **Detail polish.** Each quote from the posting appears once; then a final polish pass over every view.
- **Application answers.** The six unused answers become real, optional answers (the sensitive ones never guessed),
  and the doctor and Finish setup count only answers the agent uses. The section becomes a real form: groups with
  counts, "Show only empty", the right control for each kind, one sensitive note per group, and a Save bar that stays
  in view while there are unsaved changes.

- **A new look (added 2026-12-11, tickets 08 and 09).** The user found the board "too corporate, 90s" and chose a
  new visual world in an Impeccable direction round: the board as an airport departures list. A yellow
  next-decision band, a stage list that filters, and every Job as a row with its route of stages (passed solid,
  current yellow, future dashed), in light and dark. It replaces the columns, so ticket 03 (phone column chips) is
  superseded by 08's phone chip row, and 04 applies to the expanded row. The direction contract is in
  `.impeccable/surfaces/src-give-me-jobs-board-page-html.md`; product facts are in `PRODUCT.md`. Order: 01, 02, 08, 09,
  04, 05, 06, 07; after 07 the orchestrator runs Impeccable's finish review and writes DESIGN.md.

## User Stories

**Run now**
1. As a Candidate, I want a Run now button on the board, so that I can search for Jobs without a terminal.
2. As a Candidate, I want the header to say a Run is running, since when, and in which Apply mode, so that I know the
   agent is working.
3. As a Candidate, I want the header to show when the last Run started and ended, in my computer's local time ("today
   at 09:12"), and whether it finished or failed and why, so that I know how fresh the board is.
4. As a Candidate, I want the board to fill in by itself as the Run finds Jobs and when it ends, so that I never have
   to reload.
5. As a Candidate, I want to be told plainly when a Run is already running (from the schedule, a terminal or the
   board), so that two Runs never apply twice.
6. As a Candidate, I want a Run that was cut off (the computer turned off, the process killed) to show as interrupted
   instead of running forever, so that I can start a new one.
7. As a Candidate in Assisted or Auto mode, I want to know before the Run starts that it will open the browser or
   submit applications, so that nothing surprises me.

**Finish setup**
8. As a Candidate, I want Finish setup to take one line that says how many steps are left and the next one, so that my
   Jobs are on the first screen.
9. As a Candidate, I want to open the full list when I want it, and have it stay open across live refreshes.
10. As a Candidate, I want the count to match the marks: required steps left, and steps not checked yet, said apart.

**Phones**
11. As a Candidate on a phone, I want chips for the columns with their counts, so that I can see all of them and jump
    to one.
12. As a Candidate on a phone, I want the chip of the column in view marked, so that I know where I am.

**Cards and detail**
13. As a Candidate, I want "Move to" near the top of an expanded card, so that moving a card doesn't mean scrolling.
14. As a Candidate, I want the expanded card to show the top reasons only, with the full breakdown in the detail.
15. As a Candidate, I want each quote from the posting shown once in the detail.

**Preferences**
16. As a Candidate, I want every Preferences field to look and behave the same, in light and dark, on desktop and phone.

**Application answers**
17. As a Candidate, I want every answer in my answers file to be one I can fill in on the page and the agent uses, so
    that nothing I write is ignored.
18. As a Candidate, I want the doctor and Finish setup to list only answers the agent uses as missing, so that the
    list tells me what really waits on me.
19. As a Candidate, I want each group to say how many answers are filled in, and to show only the empty ones, so that
    I can finish quickly.
20. As a Candidate, I want lists and Yes / No / Not answered yet choices where the answers are fixed, so that I can't
    type something a form won't take.
21. As a Candidate, I want the sensitive note once per group, and the Save button in view while I have changes, so
    that the form is short and I don't lose what I typed.

## Implementation Decisions

- **The board's one page stays one HTML page:** no Node at runtime, no outside requests, nonce'd inline styles and
  scripts, existing tokens (`--step-*`, `--space-*`, colors). Copy uses the GLOSSARY's terms (Run, Apply mode, Fact
  bank, Finish setup).
- **Run now:**
  - `POST /api/run` (token-checked like every other POST) starts `gmj run-daily` as its own process, with no console
    window (`processes.NO_WINDOW`) and detached from the board, so closing the tab or the board doesn't stop it. The
    server answers at once; it doesn't wait for the Run.
  - The board starts it the way a person in a terminal would: not `--scheduled`, with the Apply mode from Preferences.
  - **One Run at a time** is enforced where every Run starts (`runs.daily`), not only in the board. A second start
    while one is running is refused, saying when the running one started. The CLI prints that and exits non-zero; the
    board shows it next to the button.
  - **Interrupted Runs:** a Run left `in_progress` whose process is gone counts as interrupted. It never blocks a new
    Run and the header says "interrupted". The mechanism (e.g. recording the Run's process id and checking it is
    alive) is the implementer's; it must work on Windows and be covered by tests.
  - **Local time:** Run times are stored in the computer's local time (`now_iso`) and shown with the existing
    `_moment` wording ("today at 09:12"). A test pins this.
  - The header shows: before the first Run, "No Run yet"; while running, "Running since 14:02 · Dry run", with the
    button disabled and reading "Running…"; after, "Last Run today at 09:00, finished at 09:12 · Dry run", or "failed"
    with the reason, or "interrupted".
  - In Assisted or Auto mode the button asks first, saying what the mode will do. In Dry run it starts at once.
  - Live refresh already follows the tracker (`live.py`), so the header and columns update during the Run with no new
    mechanism.
- **Finish setup:** the item list stays as `checklist.py` builds it. The headline counts required steps left and,
  separately, steps not checked yet, and names the next step and its fix button. Open or closed is remembered for the
  page's life, like expanded cards.
- **Phone column chips:** only below the narrow breakpoint already used for one-column lanes. One chip row for each
  group (Before submitting, After submitting). Chips are buttons that scroll their column into view; the chip of the
  column in view gets `aria-current`. 44px targets.
- **Expanded card:** the top two strengths and the first lacking item come from data the card already has. The rest
  is in the detail window ("N more in the detail" opens it).

## Testing Decisions

- **TDD at the existing seams:** `runs.daily` (the one-Run guard, interrupted Runs), the board JSON (`model.header`),
  the server routes with a fake launcher (no real Run starts in tests), `checklist.py` (the counts).
- **The real-browser smoke test** (`tests/test_board_browser.py`) grows to cover: Run now with a stubbed launcher
  showing "Running…" and then the finished header; the one-line Finish setup opening and closing. Other browser checks
  stay throwaway and uncommitted.
- Date fixtures are relative to today (a fixed date expired on 2026-12-05).
- **Design check for every ticket:** real-browser screenshots of every view the ticket
  touches, light and dark, 1366 wide and 390 wide, fictional data only (`profile.example/`,
  `tests/fixtures/sample_jobs.json`), never `data/`. Fix what fails before resolving.

## Out of Scope

- Stopping or cancelling a running Run from the board.
- Choosing the Apply mode on the button (it comes from Preferences).
- Showing a Run's live step-by-step progress beyond "Running since".
- Changing the schedule, Run steps, scores or Eligibility rules.
- A PRODUCT.md or DESIGN.md beyond what the new look needs (PRODUCT.md and the direction contract were added with ticket 08 at the user's direction; DESIGN.md comes from the finish review after 07).
