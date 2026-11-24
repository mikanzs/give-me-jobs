# Spec: Job board — a local, visual way to follow and steer the search

Status: ready-for-agent
Order: 3 of 3 (depends on Foundation; shows the explanations from Transparent scores once they exist)

## Problem Statement

The Candidate follows the search through terminal commands that need 8-character job ids, an Excel export and
markdown reports. They can't see at a glance:
- what is moving;
- which Applications were really Submitted and how long ago;
- what the latest search found and how good it was;
- what is waiting on them.

Acting on anything means typing commands: recording a Response, answering a Pending question, changing Preferences.
Cover letters are attached without anyone reading them, even though they go out on the highest-fit Jobs. People who
don't use a terminal, the audience the tool is meant to grow to, can't use it at all.

## Solution

A board that opens from a desktop shortcut (or `gmj ui`) and runs entirely on the Candidate's machine:

- **Kanban** of Jobs:
  - columns before submitting: Qualified, Review, Ready, Needs you;
  - columns after submitting: Unconfirmed, Submitted, In process, Offer, Closed;
  - cards show both scores, what's strong and lacking, and how long ago things happened;
  - refreshes live while a Run moves cards.
- **Latest search** tab: every Job first found in a Run, ranked, with filtered-out Jobs collapsed with their reasons,
  and a picker for earlier Runs.
- **Card detail:**
  - Eligibility evidence and score breakdowns;
  - files and timeline;
  - Pending questions answered in place;
  - Cover letter approval: a drafted letter waits for the Candidate, and the Job is only Ready once it's approved.
- **Updates by dragging,** after submission only. Moving a card into Submitted requires typed evidence.
- **Preferences page** for everything: search, applying, schedule, Application answers, AI choice, board view.
  Secrets only show whether they're set.
- **Finish setup checklist** that guides a new Candidate.

Everything uses the glossary's plain words: no job ids, no internal codes.

## User Stories

**Opening the board**

1. As a Candidate who doesn't use a terminal, I want a desktop shortcut that opens the board, so that I never need a command line.
2. As a Candidate, I want the shortcut to reuse the board if it's already running, so that I don't end up with duplicates or errors.
3. As a Candidate, I want `gmj ui` to open the same board, so that terminal users have the same entry point.
4. As a Candidate, I want the board to work with no internet connection and load nothing from outside my machine, so that my data stays local.
5. As a Candidate, I want the board reachable only from my own computer, so that nobody on my network can see my search.
6. As a Candidate, I want other websites open in my browser to be unable to read or change my board, so that a malicious page can't act on my behalf.

**Kanban**

7. As a Candidate, I want a column for every step before and after submitting, so that I see the whole search in one place.
8. As a Candidate, I want each card to show company, title, Fit score with its word, ATS match with "Estimate", and the top strengths and lacking items, so that I can triage without opening it.
9. As a Candidate, I want Submitted cards to say how long ago they were sent and when a follow-up is due, so that I know what to chase.
10. As a Candidate, I want each card to say how long it has been in its column, so that stuck Jobs stand out.
11. As a Candidate, I want the Needs you column to say what each Job needs from me (answer a question, approve a cover letter, apply on a site that needs my own account, review a CV), so that I can clear it quickly.
12. As a Candidate, I want Jobs with a drafted cover letter shown in Needs you until I approve the letter, so that nothing goes out unread.
13. As a Candidate, I want only confirmed submissions in Submitted, and sent-but-unconfirmed ones in Unconfirmed, so that "succeeded" always means confirmed.
14. As a Candidate, I want Responses (review, assessment, interview) in In process and offers in Offer, so that I see real progress.
15. As a Candidate, I want rejected, withdrawn and taken-down Jobs in Closed with the reason, so that the board stays clean but honest.
16. As a Candidate, I want low-fit and filtered-out Jobs hidden behind a toggle that shows why each was dropped, so that I can audit the filter without clutter.
17. As a Candidate, I want a header showing when the last Run happened, its Apply mode and whether a Run is in progress, so that I know how fresh the board is.
18. As a Candidate, I want the board to refresh by itself while open and highlight cards that just moved, so that I can watch a Run work.
19. As a Candidate, I want ATS match left off a card until it has actually been calculated, so that I never see a placeholder number.

**Card detail**

20. As a Candidate, I want to open a card and see the Eligibility verdict with the posting's own words, so that I can trust or challenge it.
21. As a Candidate, I want the full Fit and ATS match breakdowns in the card detail, so that every number is traceable.
22. As a Candidate, I want to open the Tailored CV, the Cover letter and the application screenshots from the card, so that I can see exactly what was or will be sent.
23. As a Candidate, I want a timeline of everything that happened to the Job (found, scored, prepared, blocked, submitted, Responses, my own updates), so that I have the full history.
24. As a Candidate, I want links to the posting and the application page, so that I can check them myself.

**Updating by dragging**

25. As a Candidate, I want to drag a card between the after-submitting columns to record a Response, an Offer, a rejection or a withdrawal, so that tracking an outcome takes one move.
26. As a Candidate, I want moving a card into Submitted to require typed evidence (an application id, a confirmation email, "I applied myself on their site"), so that "Submitted" always means confirmed.
27. As a Candidate, I want to move a Manual Job to Submitted after applying on the employer's own site, with evidence, so that applications I did myself are tracked too.
28. As a Candidate, I want to move an Unconfirmed Application to Submitted once I find the confirmation, with evidence, so that the record becomes accurate.
29. As a Candidate, I want to dismiss a Job I'm not interested in into Closed as "not interested", so that it leaves my board without being applied to.
30. As a Candidate, I want drags into columns the agent manages refused with a plain explanation, so that I can't put the record into an impossible state.
31. As a Candidate, I want every change I make recorded in the Job's timeline, and the CLI and reports to reflect it, so that the board and the other tools never disagree.

**Pending questions**

32. As a Candidate, I want to answer a Pending question inside the card, so that a Blocked Job can move on.
33. As a Candidate, I want to choose to reuse my answer for the same question in other applications, so that I answer each question once.
34. As a Candidate, I want sensitive questions (work authorization, compensation, relocation, nationality and the like) clearly marked and never pre-filled, so that I decide them deliberately.
35. As a Candidate, I want a Job to leave Blocked once its last Pending question is answered, so that the next Run picks it up.

**Cover letter approval**

36. As a Candidate, I want to read a drafted Cover letter inside the card, so that I can judge it before it's used.
37. As a Candidate, I want to approve a drafted letter so the Job becomes Ready, so that only letters I've read are sent.
38. As a Candidate, I want to ask for a rewrite, optionally saying what to change, so that I can fix a letter without editing files.
39. As a Candidate, when a letter isn't required by the form, I want to choose to apply without it, so that a letter I don't like never blocks an application.
40. As a Candidate, I want dry-run Runs allowed to use an unapproved draft, but assisted and auto modes never to submit one, so that previews work while real submissions stay safe.
41. As a Candidate who uses the terminal, I want commands to approve, rewrite or drop a Cover letter, so that the approval step doesn't require the board.

**Latest search**

42. As a Candidate, I want a Latest search tab listing every Job first found in the most recent Run, ranked by Fit score, so that I can judge today's search.
43. As a Candidate, I want each row to show Fit score, ATS match, Eligibility, source, company, title and the posting's age, so that I can compare at a glance.
44. As a Candidate, I want filtered-out Jobs collapsed at the bottom with the reason for each, so that I see what was dropped and why.
45. As a Candidate, I want to pick an earlier Run from a list, so that I can compare searches over time.
46. As a Candidate, I want a row to open the same detail as its card, so that the views stay consistent.

**Preferences and setup**

47. As a Candidate, I want to edit my search Preferences (queries, sources, freshness, score thresholds, companies to watch) in the board, so that I never edit configuration files.
48. As a Candidate, I want to edit how the agent applies (Apply mode, daily maximum, browser visibility) in the board, so that I control the risk level.
49. As a Candidate, I want switching to auto mode to ask me to confirm, so that I never enable automatic submission by accident.
50. As a Candidate, I want to edit the schedule's days and times and have the scheduled tasks updated for me, so that changing my routine takes one step.
51. As a Candidate, I want to fill in and change my Application answers in the board, with sensitive ones clearly marked, so that blocked forms can proceed.
52. As a Candidate, I want to choose the AI option (Claude Code subscription, API key, local model, none) in the board, so that I control cost and privacy.
53. As a Candidate, I want secrets to show only "set" or "missing", never their value, and never be editable in the browser, so that they can't leak through the page.
54. As a Candidate, I want my board view (hidden columns, sort order) remembered in my browser, so that the board opens the way I left it.
55. As a Candidate, I want every Preference saved only to my local files, never to the shared defaults, so that my choices never get committed.
56. As a Candidate, I want invalid values refused with a plain explanation, so that I can't break the next Run.
57. As a new Candidate, I want a Finish setup checklist (profile present, Application answers missing, AI option working, browser automation, schedule installed, optional email monitor), with a link to fix each item, so that I know exactly what's left.
58. As a Candidate whose setup is complete, I want the checklist out of my way, so that the board stays focused on Jobs.

## Implementation Decisions

**Delivery**
- A small HTTP layer inside the package serves one HTML/JS page and a JSON interface. There's no Node toolchain and
  no build step.
- The page loads no external resources: no CDNs or web fonts, and any drag-and-drop helper is vendored.
- `gmj ui` starts the server, binds 127.0.0.1 on a fixed default port with a fallback, and opens the browser. If an
  instance is already running it opens that one.
- The Windows desktop shortcut created by setup calls the same entry point.

**Local security**
- The server answers only requests whose Host header is the loopback address.
- Every state-changing request must carry a per-launch token embedded in the served page and come from the page's
  own origin. This blocks cross-site requests and DNS rebinding.
- Secrets are never sent to the page.

**Board model**
- The interface serves columns already computed from the tracker. Candidate-facing labels and reasons come from
  glossary vocabulary, and internal ids and codes never reach the page except as opaque card keys.

  | Column | Contains |
  |---|---|
  | Qualified | Qualified stage |
  | Review | Review queue |
  | Ready | prepared, with the Cover letter approved, not needed, or dropped |
  | Needs you | Blocked, Manual, or prepared with a draft Cover letter, each with its reason |
  | Unconfirmed | Application submission unconfirmed |
  | Submitted | confirmed submission with no Response yet |
  | In process | in review, assessment, interview, information requested |
  | Offer | Offer |
  | Closed | rejected, withdrawn, not interested, or posting closed |

  Low-fit and filtered-out Jobs are served separately for the toggle.
- Card summaries carry:
  - Fit and ATS match from the Transparent scores explanations, with ATS match omitted when absent;
  - the time since entering the column, from timeline events;
  - the time since submission;
  - the follow-up due date.

**Runs**
- A Run is recorded with its start, end, Apply mode, status (in progress, finished, failed) and counts.
- Each Job records the Run that first found it. Latest search reads that.
- The board's header and live refresh read the current Run's status. The page polls the interface every few seconds
  and diffs card positions to highlight moves.

**Updates**
- Drags call the same domain operations as the CLI's status command, so both produce the same tracker changes and
  timeline events.
- Allowed moves:
  - between Submitted, In process, Offer and Closed;
  - Unconfirmed → Submitted, with evidence;
  - Manual → Submitted, with evidence, creating the Application record;
  - any before-submitting column → Closed as "not interested".
- Every other move is refused with a reason.
- Evidence is stored as the Application's confirmation evidence, marked as confirmed by the Candidate.

**Pending questions**
- Answering reuses the existing answer operation, and "reuse for other applications" reuses the remember option.
- The sensitive flag comes from the existing field classification.
- The Job's stage returns to Qualified when its last open question is answered, as today.

**Cover letter states**
- A Job's letter is one of: not needed, draft, approved, dropped, or required-but-missing.
- Prepare produces a draft.
- Approve, rewrite (with optional guidance, through the same generation and fabrication guard) and drop (only when
  the form doesn't require a letter) are domain operations exposed through both the board and new CLI commands.
- The apply queue and the apply step refuse to submit with a draft letter in assisted and auto modes. Dry run may
  use a draft.
- Required-but-missing goes to Blocked with that reason.

**Preferences**
- The interface reads the merged settings, and writes only the local Preferences override and the personal
  Application answers.
- Values are validated before saving.
- Switching to auto requires an explicit confirmation flag.
- Schedule edits re-install the scheduled tasks through the existing scheduler.
- Secrets appear only as set or missing. Board-view preferences live in the browser's local storage, wrapped so the
  board works when storage is unavailable.

**Finish setup checklist**
- Computed by the same checks as `gmj doctor`: profile presence, missing Application answers, AI availability,
  browser runtime, schedule, email monitor.
- Hidden once every required item passes.

**Concurrency**
- The board and a scheduled Run may write to the tracker at the same time. The tracker uses write-ahead logging and
  short retries so neither fails on a lock.

**Language and scope**
- The interface is in English for release 1.
- The layout targets a desktop browser and stays usable on a narrow window.

## Testing Decisions

- **Good tests** drive the board the way the page does, through the JSON interface, and assert what the Candidate
  would see:
  - which column a Job is in;
  - what its card says;
  - whether a move is accepted;
  - what the CLI shows afterwards.
  They never assert internal helpers or HTML structure beyond what the smoke test needs. The AI is faked.
- **Seam 2: the board's JSON interface,** run in-process against a throwaway workspace with the fictional example
  candidate. Tests:
  - the column mapping for every stage and status combination;
  - card summaries containing no internal ids or codes;
  - ATS match omitted when absent;
  - time-since values;
  - allowed and refused drags, including Submitted requiring evidence and the evidence stored;
  - dismissing to Closed;
  - answering a Pending question unblocking the Job;
  - approving a letter moving the Job to Ready;
  - rewrite going through the fake AI and the fabrication guard;
  - dropping refused when the letter is required;
  - assisted and auto apply refusing a draft letter;
  - Preferences writes changing only the local override and the personal answers, never the shared defaults;
  - secrets never present in any response;
  - the auto-mode confirmation requirement;
  - the setup checklist states;
  - Latest search returning a Run's Jobs ranked, with filtered ones carrying reasons;
  - requests with a foreign Host or Origin, or without the token, being rejected.
- **One real-browser smoke test** with Playwright: open the board, see the columns and a card, drag a card from
  Submitted to In process, and see it move.
- **Seam 1** covers the new domain operations independently of the interface: Cover letter states, Run records,
  first-found Run.
- **Prior art:**
  - the real-browser apply test that drives a local form;
  - the workspace and app fixtures;
  - the existing status and answer behaviour exercised through the pipeline.

## Out of Scope

- An apply button on the board (possible later).
- Onboarding a new candidate's Fact bank (Claude Code `/onboard`, then CV upload in the board).
- Serving the board from Docker or to other devices.
- Translations into Portuguese or Spanish.
- Launchers for macOS and Linux (Windows shortcut only in release 1; `gmj ui` works everywhere).
- Notifications.
- Calculating scores (Transparent scores spec).

## Further Notes

- Every Candidate-facing word must come from the glossary. If a new concept appears, add it there first.
- Transparency is a hard requirement: every number on a card must open to its explanation, and a number that can't
  be explained isn't shown.
- "Succeeded" means Submitted (confirmed), and the board must never blur Unconfirmed into Submitted.
