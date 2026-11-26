# Spec: Card at a glance — compact cards with colored scores, posting date and location tags

Status: ready-for-agent
Order: after Job board (builds on its cards, card detail and Latest search)

## Problem Statement

Board cards show everything at once: scores, the ATS system's label, before → after, strengths, lacking items and
times. With many Jobs, the columns get long and hard to scan. Three things the Candidate wants to judge first are
missing or hard to read:
- how good the chances are: the scores are plain text with nothing that stands out;
- how fresh the posting is: the card doesn't say when the posting was published;
- where the employer hires from: whether it's a Brazil-based role or an employer abroad, and whether it's remote
  from Brazil, LATAM or the US. Today only the Eligibility verdict inside the detail says this.

## Solution

- **Compact cards.** Each card shows only:
  - company and title;
  - the Fit score and the ATS match, colored by chance;
  - the location tags;
  - the posting date;
  - the urgent lines: what a Needs you card needs, and a follow-up that is due.
- **Expand in place.** Clicking a card expands it inside its column to show what cards show today. Clicking it again
  collapses it.
- **Full detail.** A small button in the card's top corner opens the full card detail window, the one clicking opens
  today.
- **Score colors.** A score's color follows its existing meaning:
  - Fit score: Excellent and Strong in bold green, Possible in yellow, Low in a soft red;
  - ATS match: Tier A and B in bold green, C in yellow, D in a soft red.
  - The word and the tier stay in the text, so color is never the only signal.
- **Posting date.** "Posted 12 Nov 2026 · 14 days ago", from the date the source published the posting, or "Posting
  date not given".
- **Location tags:**
  - **National** or **International**, by where the employer hires;
  - **Remote: Brazil**, **Remote: LATAM**, **Remote: US** and **Remote: anywhere**, each only when the posting says so.
  - The card detail shows the posting's own words behind each tag.
  - Jobs open only to the US stay filtered out, as today.

Every view (compact, expanded, full detail) must be readable and visually appealing in light and dark mode. It gets a
design check with real screenshots before a ticket is done.

## User Stories

**Compact cards**
1. As a Candidate, I want cards compact by default (company, title, scores, tags, posting date), so that I can scan a long column quickly.
2. As a Candidate, I want Needs you cards to keep saying what they need, and Submitted cards to keep a due follow-up, so that what waits on me is visible without opening anything.
3. As a Candidate, I want a click on a card to expand it in place and show today's card content (strengths, lacking items, ATS system label, before → after, times), so that I can look closer without losing my place.
4. As a Candidate, I want a second click to collapse it, so that the column stays short.
5. As a Candidate, I want a clear button in the card's top corner that opens the full detail window, so that I can still reach everything about the Job.
6. As a Candidate, I want cards I expanded to stay expanded when the board refreshes live, so that a Run doesn't collapse what I'm reading.
7. As a keyboard user, I want to expand, collapse and open the detail with the keyboard, so that the board works without a mouse.
8. As a Candidate, I want dragging cards after submission to work as before, compact or expanded.

**Score colors**
9. As a Candidate, I want the Fit score in bold green when it's Excellent or Strong, yellow when Possible and soft red when Low, so that I see my chances at a glance.
10. As a Candidate, I want the ATS match colored the same way by its tier (A–B green, C yellow, D soft red), so that a high percentage with a missing Must-have doesn't look like a sure thing.
11. As a Candidate, I want the same colors on cards, Latest search rows and the card detail, so that they mean one thing everywhere.
12. As a Candidate with color-vision differences, I want the word and the tier still written next to the number, so that color is never the only signal.

**Posting date**
13. As a Candidate, I want each card to say when the posting was published on its platform, both the date and how long ago, so that I prioritise fresh postings.
14. As a Candidate, I want "Posting date not given" when the source doesn't say, never a made-up date, so that I can trust what I see.

**Location tags**
15. As a Candidate, I want a National tag for Brazil-based roles and an International tag for employers abroad hiring remotely, so that I know what kind of contract and employer to expect.
16. As a Candidate, I want Remote: Brazil, Remote: LATAM, Remote: US and Remote: anywhere tags, each shown only when the posting says so, so that I know who the employer is willing to hire.
17. As a Candidate, I want the card detail to show the posting's own words behind each tag, so that I can check the tag myself.
18. As a Candidate, I want Jobs open only to the US to stay filtered out, so that the board shows only Jobs I can be hired for.

## Implementation Decisions

**Compact and expanded cards**
- The board's JSON keeps serving the full card summary. Compact versus expanded is purely the page's rendering.
- The page keeps the set of expanded card keys across live re-renders. It's in memory only: a reload starts compact.
- The detail opener is a real button in the card's top corner, with an accessible name ("Open the full detail").
  - Clicking it never also toggles the card.
  - Clicking anywhere else on the card toggles expand and collapse.
  - Enter or Space on the card toggles it; Enter on the button opens the detail.
- Latest search rows keep opening the detail on click.

**Score colors**
- Each score's chance comes from its existing meaning; no new thresholds are introduced:
  - Fit: the band word (`explanation.band`).
  - ATS match: its tier (`ats_match.tier`).
- The board's JSON carries a plain `chance` per score (`high`, `medium`, `low`). The page maps it to the existing
  `--good` / `--warn` / `--bad` colors, with a softer red for low.
- An ATS match with no tier stays neutral.
- Text contrast meets WCAG AA (4.5:1) in both themes.

**Posting date**
- Cards show `published_at` as the date the source published the posting. It uses the same wording as Latest search
  ("Posted …", "Posting date not given"), shared from one place.
- No source may set an invented date:
  - a manually added Job (`gmj add`) has no posting date unless one is given;
  - a source's "updated" date isn't a posting date (today Greenhouse falls back to `updated_at`).
- An unknown date is never age-filtered, as today.

**Location tags**
- Tags are computed by rules from the Job's stored location field, workplace and description. They reuse the
  Eligibility module's term lists and evidence snippets, with no AI call and no new tracker column.
- **National:** the role is based in Brazil (a Brazilian location, a Brazilian entity, or CLT/PJ in Brazil).
  **International:** an employer abroad hiring remotely (LATAM, worldwide, contractor/EOR).
  - At most one of the two. Neither when the posting doesn't say.
- **Remote: Brazil / LATAM / US / anywhere:** each when the location field or the description says the employer hires
  remotely from there.
  - A Job can carry several.
  - "Remote: US" appears only on Jobs that also pass Eligibility. US-only Jobs stay filtered out by the unchanged
    Eligibility rules.
- The card detail lists each tag with its evidence snippet, next to the Eligibility verdict.
- Tags use glossary words only. "Remote-friendly" is an _Avoid_ word.

**Design check (every ticket that changes the page)**
- Take real-browser screenshots of the board with the fictional example candidate's workspace, never the Candidate's
  own `data/`:
  - views: compact, expanded and full detail;
  - light and dark color schemes;
  - widths: 1366×768 and a narrow window (about 800 px).
- Review them for readability and visual quality: hierarchy, spacing, alignment, truncation, overlap, contrast, and
  consistent chips and buttons. Fix what fails before the ticket is done.
- Screenshots are working files and are never committed.

## Testing Decisions

- **Seam 2 (board JSON, in-process):**
  - card summaries carry the score `chance`, the posting date wording and the location tags;
  - the detail carries each tag's evidence;
  - no internal ids or codes appear.
- **Location rules:** table tests over location, workplace and description, including:
  - Brazil-only;
  - LATAM;
  - worldwide;
  - US + LATAM (Remote: US and Remote: LATAM);
  - US-only (still filtered out, no card);
  - a Brazilian location with no remote statement.
- **Sources:** a manual add and a Greenhouse posting with only `updated_at` have no posting date.
- **The single real-browser smoke test** (`tests/test_board_browser.py`) grows to cover:
  - a card compact by default, expanding on click, collapsing on a second click;
  - the corner button opening the detail;
  - an expanded card staying expanded across a live refresh.
  Other browser checks stay throwaway and uncommitted.

## Out of Scope

- Changing Eligibility rules, or applying to US-only Jobs.
- Remembering expanded cards across page reloads.
- New score thresholds, or any change to how scores are calculated.
- Location tags for countries other than Brazil, LATAM and the US.
