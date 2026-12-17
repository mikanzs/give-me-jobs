---
name: give-me-jobs Job board
description: A departures board for one person's job search. One yellow sign says the next decision, and every Job is a row on its way to an outcome.
colors:
  ground: "#efefec"
  row: "#ffffff"
  ink: "#111111"
  muted: "#5c5c57"
  line: "#d6d6cf"
  chip: "#f1f1ec"
  bar: "#ffffff"
  bar-line: "#dcdcd6"
  rail: "#ffffff"
  brand: "#111111"
  field-line: "#8a8a83"
  future-line: "#8a8a83"
  past: "#111111"
  past-ink: "#ffffff"
  sign-edge: "#111111"
  good: "#0b7a4e"
  warn: "#8a5a00"
  warn-bg: "#f6ecdc"
  bad: "#b3261e"
  stamp: "#c8372b"
  sign: "#ffcc00"
  sign-ink: "#111111"
  sign-hover: "#f2c200"
  sign-plate: "#111111"
  sign-plate-hover: "#2b2b28"
  ground-dark: "#0f0f0e"
  row-dark: "#1b1b19"
  ink-dark: "#f2f2ee"
  muted-dark: "#a3a39b"
  line-dark: "#34342f"
  chip-dark: "#26261f"
  bar-dark: "#000000"
  rail-dark: "#000000"
  brand-dark: "#ffcc00"
  field-line-dark: "#77776f"
  future-line-dark: "#6e6e66"
  past-dark: "#f2f2ee"
  past-ink-dark: "#111111"
  sign-edge-dark: "#ffcc00"
  good-dark: "#4fd39a"
  warn-dark: "#f0b43c"
  warn-bg-dark: "#2e2614"
  bad-dark: "#ff8a80"
  stamp-dark: "#ff6b5e"
typography:
  display:
    fontFamily: "\"Segoe UI\", system-ui, -apple-system, \"Helvetica Neue\", Roboto, Arial, sans-serif"
    fontSize: "24px"
    fontWeight: 800
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  headline:
    fontFamily: "\"Segoe UI\", system-ui, -apple-system, \"Helvetica Neue\", Roboto, Arial, sans-serif"
    fontSize: "19px"
    fontWeight: 800
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  title:
    fontFamily: "\"Segoe UI\", system-ui, -apple-system, \"Helvetica Neue\", Roboto, Arial, sans-serif"
    fontSize: "16.5px"
    fontWeight: 800
    lineHeight: 1.3
    letterSpacing: "-0.005em"
  figure:
    fontFamily: "\"Segoe UI\", system-ui, -apple-system, \"Helvetica Neue\", Roboto, Arial, sans-serif"
    fontSize: "22px"
    fontWeight: 800
    lineHeight: 1.1
    fontFeature: "\"tnum\""
  body:
    fontFamily: "\"Segoe UI\", system-ui, -apple-system, \"Helvetica Neue\", Roboto, Arial, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.45
    fontFeature: "\"tnum\""
  body-small:
    fontFamily: "\"Segoe UI\", system-ui, -apple-system, \"Helvetica Neue\", Roboto, Arial, sans-serif"
    fontSize: "12.5px"
    fontWeight: 400
    lineHeight: 1.4
  label:
    fontFamily: "\"Segoe UI\", system-ui, -apple-system, \"Helvetica Neue\", Roboto, Arial, sans-serif"
    fontSize: "11.5px"
    fontWeight: 700
    lineHeight: 1.4
    letterSpacing: "0.08em"
  stop:
    fontFamily: "\"Segoe UI\", system-ui, -apple-system, \"Helvetica Neue\", Roboto, Arial, sans-serif"
    fontSize: "10.5px"
    fontWeight: 800
    lineHeight: 1.2
    letterSpacing: "0.02em"
rounded:
  stop: "3px"
  chip: "4px"
  control: "6px"
  tag: "9px"
  detail: "10px"
  dialog: "12px"
  pill: "999px"
spacing:
  space-1: "4px"
  space-2: "8px"
  space-3: "12px"
  space-4: "16px"
  space-5: "24px"
  space-6: "32px"
  gutter: "28px"
  gutter-phone: "14px"
  rail: "232px"
  target: "36px"
  target-touch: "44px"
components:
  top-bar:
    backgroundColor: "{colors.bar}"
    textColor: "{colors.brand}"
    height: "60px"
    padding: "8px 28px"
  top-bar-dark:
    backgroundColor: "{colors.bar-dark}"
    textColor: "{colors.brand-dark}"
  next-band:
    backgroundColor: "{colors.sign}"
    textColor: "{colors.sign-ink}"
    typography: "{typography.display}"
    padding: "16px 28px"
  next-band-quiet:
    backgroundColor: "{colors.row}"
    textColor: "{colors.ink}"
    padding: "12px 28px"
  next-open:
    backgroundColor: "{colors.sign-plate}"
    textColor: "{colors.sign}"
    rounded: "{rounded.control}"
    height: "44px"
    padding: "0 16px"
  next-open-hover:
    backgroundColor: "{colors.sign-plate-hover}"
  run-now:
    backgroundColor: "{colors.sign}"
    textColor: "{colors.sign-ink}"
    rounded: "{rounded.control}"
    height: "{spacing.target}"
    padding: "0 16px"
  run-now-hover:
    backgroundColor: "{colors.sign-hover}"
  button-outline:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    height: "{spacing.target}"
    padding: "0 12px"
  button-outline-hover:
    backgroundColor: "{colors.chip}"
  button-save:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.row}"
    rounded: "{rounded.control}"
    height: "{spacing.target}"
    padding: "0 16px"
  button-go:
    backgroundColor: "{colors.sign}"
    textColor: "{colors.sign-ink}"
    rounded: "{rounded.control}"
    height: "{spacing.target}"
  stage-selected:
    backgroundColor: "{colors.sign}"
    textColor: "{colors.sign-ink}"
    height: "{spacing.target}"
    padding: "4px 20px"
  departures-row:
    backgroundColor: "{colors.row}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "10px 12px"
  departures-row-dark:
    backgroundColor: "{colors.row-dark}"
    textColor: "{colors.ink-dark}"
  stop-passed:
    backgroundColor: "{colors.past}"
    textColor: "{colors.past-ink}"
    typography: "{typography.stop}"
    rounded: "{rounded.stop}"
    padding: "4px 1px"
  stop-current:
    backgroundColor: "{colors.sign}"
    textColor: "{colors.sign-ink}"
    typography: "{typography.stop}"
    rounded: "{rounded.stop}"
    padding: "4px 1px"
  stop-future:
    backgroundColor: "transparent"
    textColor: "{colors.muted}"
    typography: "{typography.stop}"
    rounded: "{rounded.stop}"
    padding: "4px 1px"
  stop-closed:
    backgroundColor: "{colors.chip}"
    textColor: "{colors.ink}"
    typography: "{typography.stop}"
    rounded: "{rounded.stop}"
    padding: "4px 1px"
  status-chip:
    backgroundColor: "{colors.chip}"
    textColor: "{colors.ink}"
    rounded: "{rounded.chip}"
    padding: "4px 8px"
  status-chip-go:
    backgroundColor: "{colors.sign}"
    textColor: "{colors.sign-ink}"
  status-chip-warn:
    backgroundColor: "transparent"
    textColor: "{colors.warn}"
  stamp:
    backgroundColor: "transparent"
    textColor: "{colors.stamp}"
    rounded: "{rounded.chip}"
    padding: "1px 7px"
  field:
    backgroundColor: "{colors.row}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    height: "{spacing.target}"
    padding: "0 8px"
  detail-window:
    backgroundColor: "{colors.row}"
    textColor: "{colors.ink}"
    rounded: "{rounded.detail}"
    width: "940px"
  pref-section:
    backgroundColor: "{colors.row}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "16px 24px 24px"
    width: "880px"
  dialog:
    backgroundColor: "{colors.row}"
    textColor: "{colors.ink}"
    rounded: "{rounded.dialog}"
    width: "460px"
    padding: "16px"
---

# Design System: give-me-jobs Job board

## Overview

**Creative North Star: "The Departures Board"**

The board reads like an airport departures board for one person's job search. A full-width yellow sign at the top
says the one decision that waits. Under it, every open Job is a row, grouped by stage, with its company, role, Fit,
ATS match, route and status on one line. The route is a strip of stop chips: passed stops are solid, the current stop
is yellow, stops still ahead are dashed. Read down the column, the routes show at a glance how far each application
has come.

The board is dense and flat. It uses black type, heavy weights for names and numbers, tabular figures, thin rules and
one strong colour. Signage yellow is kept for what the Candidate should do next and where things stand now. Everything
else is ink, grey and white in light mode, or ink, graphite and black in dark mode. The page follows the computer's
colour scheme. Both schemes and both desktop and phone widths are first-class.

The board avoids the grey kanban of cards in columns. Jobs are listed by stage, not laid out as columns of cards.

**Key Characteristics:**
- One full-width yellow next-decision band, black type on it in both schemes.
- Rows as tickets: one baseline per row, a route of stop chips, a status chip, a red CONFIRMED stamp when a
  confirmation was observed.
- A stage list on the left (white in light, black in dark) that filters the list and takes dropped rows.
- System sans at 800 for names, numbers and headings; tabular figures everywhere.
- Flat surfaces with hairline rules; shadows only on dialogs and the sticky Save bar.

## Colors

The palette is ink and paper, plus one signage yellow and a small set of state colours. Each colour has a light and a
dark value (`-dark` keys). Yellow, its black ink and its hover values are the same in both schemes.

### Primary
- **Signage Yellow** (`sign`): the next-decision band, Run now, the current stop on each route, the "go" status chip
  (the Job needs the Candidate), the waiting count in the stage list, the selected stage or Preferences section, the
  detail window's decision button, and text selection. Text on it is always black (`sign-ink`). Hover darkens it to
  `sign-hover`.
- **Sign Plate Black** (`sign-plate`): the black square holding the "!" pictogram and the Open button on the band.
  It stays black in dark mode so the band looks the same in both schemes.

### Neutral
- **Ground** (`ground`, `ground-dark`): the page behind the rows. Off-white in light, near-black in dark.
- **Row White / Graphite** (`row`, `row-dark`): rows, sections, dialogs, fields and the quiet band.
- **Ink** (`ink`, `ink-dark`): all body text, focus rings, the expanded row's edge, filled Save buttons.
- **Muted Grey** (`muted`, `muted-dark`): meta lines, column heads, counts, future stop names, help text.
- **Hairline** (`line`, `line-dark`): row borders and section rules. Decorative only, never the only cue.
- **Chip Grey** (`chip`, `chip-dark`): plain status chips, hover fills, quotes in the detail window, closed stops.
- **Bar** (`bar`, `bar-dark`) and **Rail** (`rail`, `rail-dark`): the top bar and stage list. White with a hairline
  (`bar-line`) in light, black in dark. **Brand** (`brand`, `brand-dark`) is the name on the bar: black in light,
  yellow in dark.
- **Field Edge** (`field-line`, `field-line-dark`) and **Future Edge** (`future-line`, `future-line-dark`): the edges
  of fields, outline buttons and dashed future stops, kept at 3:1 or better.
- **Passed** (`past`, `past-ink`): solid passed stops and the solid line of the dated route. Black with white text in
  light; near-white with black text in dark.
- **Sign Edge** (`sign-edge`, `sign-edge-dark`): the edge or underline that marks a selected tab, stage or section.
  Ink in light, where yellow alone on white is too faint; yellow in dark.

### State
- **Good** (`good`): high Fit and ATS values, "all answered", done setup steps.
- **Warn** (`warn` on `warn-bg`): Finish setup count, "Not confirmed" chips (dashed), sensitive tags and notes, unsaved
  count on the Save bar, medium chance.
- **Bad** (`bad`): errors, overdue follow-ups, low chance, Run failure on the bar.
- **Stamp Red** (`stamp`): the CONFIRMED stamp only.

### Contrast
Every text pair is 4.5:1 or better. Non-text cues are 3:1 or better.

| Pair | Light | Dark |
|---|---|---|
| ink on row / ground | 18.9 / 16.4 | 15.4 / 17.1 |
| muted on row / ground / chip | 6.7 / 5.8 / 5.9 | 6.8 / 7.6 / 6.0 |
| good / warn / bad on row | 5.4 / 5.9 / 6.5 | 9.1 / 9.3 / 7.6 |
| warn on warn-bg | 5.1 | 8.1 |
| stamp on row | 5.2 | 6.2 |
| black on yellow | 12.5 | 12.5 |
| brand on bar | 18.9 | 13.9 (yellow on black) |
| field-line edge on row / ground | 3.5 / 3.0 | 3.8 / 4.3 |
| future-line dashes on row / ground | 3.5 / 3.0 | 3.4 / 3.7 |
| selected-cue edge (sign-edge) | ink on yellow 12.5 | yellow on black 13.9 |

Yellow on white is only 1.5:1, so in light mode every selected stage, tab and section also gets an ink edge or
underline. Hairlines (`line`) are about 1.4:1 and only divide; they never carry meaning on their own. In dark mode a
passed stop (near-white) and the current stop (yellow) differ by hue only, so the current stop is also the last solid
stop before the dashed ones, and the status chip says the state in words.

### Named Rules
**The One Sign Rule.** Yellow means "do this next" or "this is where it stands". It never decorates, never fills a
heading and never marks a closed or past state. A closed Job's last stop is neutral grey, not yellow.

**The Black-On-Yellow Rule.** Text and icons on yellow are always black (`sign-ink`), in both schemes. Yellow text
appears only on black: the dark-mode name, the band's Open button and the pictogram.

**The Ink Edge Rule.** Where yellow sits on white, an ink edge or underline carries the cue. Colour is never the only
signal.

## Typography

**Display Font:** the system sans ("Segoe UI", system-ui, -apple-system, "Helvetica Neue", Roboto, Arial, sans-serif)
**Body Font:** the same stack
**Label/Mono Font:** the same stack; there is no mono face

**Character:** one plain sans in several weights. Weight 800 does the work a display face would: company names,
headings, numbers, stop names and the stamp. Body text stays at 400. No font is downloaded; any future face must ship
inside the package.

### Hierarchy
- **Display** (800, 24px, 1.2, -0.01em): the band's "Needs you: …", page titles, the detail window's role. 19px on
  phones.
- **Headline** (800, 19px, -0.01em): stage group heads in the list, Preferences section titles, detail sections.
- **Title** (800, 16.5px): company names on rows. The brand on the bar is 800 at 20px (18px on phones).
- **Figure** (800, 22px, 1.1, tabular): Fit and ATS values, with a 12.5px/600 word under each ("Excellent",
  "Estimate"). 26px in the detail window's summary; 21px for stage counts.
- **Body** (400, 15px, 1.45): roles, reasons, help, form text. Explanations stop at 75ch.
- **Body small** (400, 12.5px): meta lines (posted date, location tags), Run status, notes.
- **Label** (700, 11.5px, 0.08em, uppercase): column heads, the stage list's "Before / After submitting", the
  expanded row's block heads ("Move to", "Why 91"), score labels on narrow rows.
- **Stop** (800, 10.5px, 0.02em, uppercase): route chip names. 10px on phones.
- **Chip** (800, 13px): status chip text.

### Named Rules
**The Tabular Rule.** All figures use tabular numerals (set once on the body), so counts, scores and dates line up
down the list.

**The Weight-Not-Size Rule.** Hierarchy comes from weight 800 against 400, not from large sizes. The largest text is
26px, for the detail window's figures.

## Layout

The board is a full-width page with no centred container. From top to bottom: the top bar (60px tall), the
next-decision band, the Finish setup line, then a two-column grid with the stage list (232px) and the departures list.
Side padding is the gutter (28px; 14px at 720px and below).

Each departures row is a seven-column grid: company, role (takes the remaining space), Fit (56px), ATS (60px), route
(350px), status (104px) and the open-in-full button. All cells sit on the row's first baseline. The meta line goes
under the role, and a due note goes under that. Rows are 8px apart and grouped by stage under 19px headings, with
24px between groups. Column heads sit above the first group.

Spacing uses a 4px base: 4, 8, 12, 16, 24, 32. Controls are 36px tall, or 44px on touch screens and at 720px and
below.

**Responsive behaviour.**
- When the list is 1020px wide or less (container query), the column heads go away. Each row stacks: company and role,
  the meta line, then Fit, ATS and status on one line with small uppercase labels, then the full-width route.
- At 720px and below (phones): the top bar becomes two rows (the name and Run status beside Run now, then the pages).
  The band puts its message beside Open. Finish setup collapses to one line. The stage list becomes a sideways
  scrolling row of pill chips under the band, with a thin rule between Before and After submitting. The detail window
  fills the screen. Nothing scrolls sideways except the chip rows.
- Preferences on desktop uses the same left rail for its section index. On phones the index becomes a sticky chip row.
- Latest search uses the same row grid in five columns and stacks below 820px.

## Elevation & Depth

The board is flat. Depth comes from tone: the bar and rail against the ground, white or graphite rows on the ground,
and hairline borders. Rows have no shadow at rest. Hover changes the border to `muted`, and an expanded row gets an ink
border.

### Shadow Vocabulary
- **Dialog** (`box-shadow: 0 24px 48px rgb(0 0 0 / .18)`, backdrop `rgba(0, 0, 0, .35)`): the confirm-move and Run
  now dialogs.
- **Detail window** (`box-shadow: 0 24px 60px rgb(0 0 0 / .32)`, backdrop `rgb(17 17 17 / .5)`): the full Job
  detail. No shadow on phones, where it fills the screen.
- **Save bar** (`box-shadow: 0 -6px 16px rgb(0 0 0 / .08)`, `.5` in dark): only while it is stuck to the bottom of
  the screen.
- **Moved row ring** (`box-shadow: 0 0 0 1px` ink): a row that just moved stage during a live refresh.
- **Refused row ring** (`box-shadow: 0 0 0 1px` warn, warn border): for 2.5 s, the row whose move was refused.
- **Notice** (`box-shadow: 0 12px 28px rgb(0 0 0 / .18)`): a notice in the corner, the result of a move. Lighter than
  the dialog's, since nothing behind it is dimmed.

### Named Rules
**The Flat Rows Rule.** Rows, sections, the band and the rail never cast shadows. Only layers above the page (dialogs,
the detail window, the stuck Save bar, a notice) do. A row's only rings are the Moved and Refused row rings.

## Shapes

Corners are small and square-ish, like printed tickets and signs. Stop chips have 3px corners. Status chips, the
stamp and the band's pictogram have 4px. Rows, fields, buttons and sections have 6px. The detail window has 10px and
dialogs have 12px. Pills (999px) are used only for the phone chip rows. Location tags use 9px.

Borders are 1px hairlines for structure, 1.5px for outline buttons, dashed future stops and dashed "Not confirmed"
chips, and 2px for the stamp. Dashed lines always mean "not yet". The CONFIRMED stamp is rotated -4 degrees.
Nothing else is rotated.

## Components

### Top bar
- **Light:** white bar, 1px hairline at the bottom, the name in black at 800 next to a 14px yellow square.
- **Dark:** black bar, no visible line, the name in yellow.
- **Pages (Board / Latest search / Preferences):** plain text buttons in muted grey at 600. The current page is in
  full ink with a 3px underline in `sign-edge` (ink in light, yellow in dark).
- **Run status and Run now:** the latest Run's status in small text, right-aligned. A running Run shows a dot before
  the text, and a failed Run shows in `bad`. Run now is the one yellow control on the bar, at 800 weight, with a play
  icon. When disabled it becomes a transparent outline.

### Next-decision band
- Full width, yellow, black text, 16px by gutter padding. On the left, a 44px black square with a yellow "!"; then
  "Needs you: <company>" at display size and what to do at 600 weight; on the right, a black Open button with yellow
  text and an arrow (44px tall).
- "Also waiting" links are underlined black text.
- **Quiet:** when nothing waits, the band becomes a white (graphite) strip with a hairline, no pictogram, a 16px
  heading and a muted line. It says so plainly.

### Finish setup line
- One line under the band on the row colour with a bottom hairline: "Finish setup", the steps left in `warn` at 600,
  the next step, a button to it, how many are not checked yet, and "Show steps" / "Check again" on the right.
- The steps open below. Each step has a mark: done is a green outline, to do is `warn` on `warn-bg`, and optional or
  unchecked is a muted outline.
- On phones it stays one line: the count and the two buttons. The rest appears with the steps.

### Stage list and phone chip row
- **Desktop:** a 232px rail (white in light, black in dark) that reaches to the bottom of the page and stays in view
  while scrolling. "All open" is at the top, then labelled groups for Before and After submitting. Each stage shows
  its name at 600 and its count at 21px/800. The selected stage is filled yellow with a 1.5px `sign-edge` inset. A
  stage with Jobs waiting for the Candidate shows its count on a yellow tab.
- **Drag and drop:** while a row is dragged, stages that accept it show a faint inset edge, and the stage under the
  pointer shows a 2px ink inset. Stages that can't take it turn to `rail-muted` text (never lowered opacity, so they
  stay readable) with a no-drop pointer.
- **Phone:** the same stages as pill chips in one row that scrolls sideways, on the rail colour, under the band. The
  selected chip is yellow with a `sign-edge` border.

### Departures row
- **Shape:** white (graphite) ticket, 1px hairline, 6px corners, 10px by 12px padding.
- **Content:** company (16.5px/800), role, a muted meta line with posted date and location tags, Fit and ATS as big
  figures with a word under each (Fit is coloured by chance: green, amber or red; no chance is muted), the route, the
  status chip, and an open-in-full corner button.
- **States:** hover shows a `muted` border. An expanded row shows an ink border. A row moved by a live refresh shows
  an ink ring and a short "moved" note.
- **Expanded:** opens in place under a hairline into three blocks side by side when they fit: "Move to" (a stage
  select), "Why <score>" (strengths marked + in green and gaps marked − in red, up to 75ch, with "N more in the
  detail" as a thick underlined link), and "ATS match". Block heads use the label style.

### Route chips
- Five equal chips in a row with 3px gaps; names in uppercase 10.5px/800.
- **Passed:** solid `past` fill with `past-ink` text.
- **Current:** solid yellow with black text.
- **Future:** 1.5px dashed `future-line` edge, muted text, no fill.
- **Closed:** where a closed Job ended, a solid `muted` edge on chip grey. Never yellow.
- Solid against dashed is the main signal, so the route reads without colour.

### Status chips and the CONFIRMED stamp
- **Status chip:** 13px/800 on chip grey, 4px corners. The "go" tone (the Candidate must act, e.g. "Your account") is
  yellow. The "warn" tone ("Not confirmed") is a dashed `warn` outline with `warn` text. The "due" tone ("Follow up")
  uses `bad` text.
- **Stamp:** "CONFIRMED" in `stamp` red, uppercase, 12.5px/800 with 0.08em letter spacing, a 2px red border, 4px
  corners, rotated -4 degrees. It appears only when a confirmation was observed. It sits under the status chip on
  rows, and right-aligned with the links in the detail window, at 15px.

### Detail window
- A dialog up to 940px wide and the window height minus 48px, with 10px corners and the detail shadow. It scrolls
  inside.
- **Head:** in the bar colours (white with a hairline in light, black in dark). It holds the company and location
  tags, the role at display size, and an outlined Close button. The head stays at the top while scrolling.
- **Summary:** a four-box strip (Fit, ATS, Eligibility, Posted) with hairline dividers and 26px figures. It becomes
  2 by 2 on phones.
- **Dated route:** the large route. 30px round marks joined by a 4px solid line for passed legs and a 3px dashed line
  for legs ahead. The current mark is yellow with an ink ring, future marks are dashed and hollow, and a closed mark
  is grey. Under each reached stop are the stop name (800), its date (ink, 600) and time (muted). On phones the marks
  are 24px.
- **Links:** "The posting" and "The application page" as 1.5px ink outline buttons with an open-in-new-tab icon, then
  the stamp when confirmed, then a dashed rule.
- **Body:** sections separated by hairlines with 19px/800 headings. Quotes from the posting sit on chip grey with 4px
  corners.
- **Phone:** fills the screen, with no corners and no shadow. Close becomes an icon-only 44px button.

### Buttons
- **Outline (default):** transparent, 1.5px `field-line` edge, ink text at 700, 6px corners, 36px tall. On hover the
  edge turns ink and the fill turns chip grey. Pressing moves it down 1px.
- **Save (primary in forms):** filled ink with row-colour text. On hover it mixes 82% ink with the row colour.
- **Go:** yellow with black text at 800, only for the decision that waits (approving the Cover letter in the detail window), and
  Run now.
- **Text link button:** underlined ink at 700, 1.5px underline (2.5px on hover).
- **Disabled:** muted text and a hairline edge, no fill.
- **Focus:** 2px ink outline, 2px offset, on every control. Inside the band the outline is black; on the top bar
  and the detail head it takes the bar's text colour (white in dark).

### Preferences controls and selects
- **Sections:** row-colour panels up to 880px wide, 1px hairline, 6px corners, 16px/24px padding, 19px/800 titles.
  Fieldsets inside sections have no box.
- **Section index:** on desktop, the left rail with the current section filled yellow and an ink inset. On phones, a
  sticky sideways chip row on the rail colour.
- **Fields:** row background, 1px `field-line` edge, 6px corners, 36px (or 44px) tall, ink text at 400. Labels are at
  700 above the field. Text fields stop at 640px.
- **Selects:** the platform arrow is replaced by a chevron drawn with two CSS gradients in the text colour, so it
  follows the scheme. 34px right padding. On hover the edge turns ink. Focus adds the 2px ink ring. Disabled selects
  use muted text and a hairline edge.
- **Checkboxes and radios:** 18px, coloured by the ink accent, beside their words, with each row 36px tall.
- **Companies to watch:** a table. When the section is 560px wide or less, each company becomes its own block.

### Application answers form
- Groups are separated by a hairline, with a 15px/800 heading and an "n of m answered" count (green when all are
  answered). A "show only unanswered" switch hides answered fields.
- A sensitive note on `warn-bg` appears once per group, and each sensitive field has a small `warn` tag.
- Short fields sit two to a row (up to 640px), lined up with subgrid even when one label wraps. There is one column on
  phones.
- **Save bar:** under the form, behind a hairline. While there are unsaved changes (or just after saving) it sticks to
  the bottom of the screen on the row colour, with the Save bar shadow. The unsaved count is in `warn` and Save is
  on the right. A field reached by keyboard scrolls clear of the bar and of the sticky index.

### Dialogs
- Up to 460px wide, row colour, 12px corners, 16px padding, the dialog shadow and a 35% black backdrop.
- A 600-weight title, the question, then a row of outline buttons. The confirm action (e.g. "Start the Run") is
  yellow. A confirmation that closes or overwrites something ("Close it" for Not interested, "Replace" for a new
  CV) is filled ink instead, never yellow, and the safe choice ("Keep it", "Keep current") has focus first.

### Notices
- The result of a move, in the bottom-right corner above the page (a full-width strip along the bottom on phones), in
  view at any scroll. Row colour, hairline border, 8px corners, the Notice shadow; at most three stack, newest last.
- A success (`role=status`) fades after 6 s, held while hovered or focused, and may carry an outline **Undo**. A
  refusal (`role=alert`) uses the warn tones and stays until closed. Each has the detail's cross as an inline SVG
  close button; Esc closes the newest.
- It slides in over 160ms on the page's ease-out; no motion with reduced motion.

### Motion
- **Easing:** `cubic-bezier(.16, 1, .3, 1)` (ease-out) everywhere.
- **Controls:** colour and border changes take 150ms; row border changes take 160ms; a button press moves 1px in
  120ms.
- **Band swap:** when the next decision changes, its text and Open button fade in from 15% opacity over 320ms.
- **Route advance:** when a row moves on, its new current (or closed) stop slides in from the stop before over 480ms.
- **Reduced motion:** all transitions are 0s, the press offset is removed, and neither animation runs. States still
  change, at once and in place.

## Do's and Don'ts

### Do:
- **Do** keep yellow for what to do next and where things stand: the next-decision band and each row's current stop
  first, then Run now, "go" status chips, the waiting count and the selected stage or section.
- **Do** put black text on yellow in both schemes, and add an ink edge wherever yellow sits on white.
- **Do** draw routes as solid (passed), yellow (current) and dashed (ahead) chips, so they read across rows without
  colour.
- **Do** keep dark mode's black bar with the name in yellow, and the black rail beside graphite rows.
- **Do** use tabular figures and weight 800 for names and numbers, and 400 for body text.
- **Do** check every new text pair at 4.5:1 and every non-text cue (edges, dashes, underlines) at 3:1 in both
  schemes.
- **Do** keep controls 36px tall, or 44px on touch screens and phones.
- **Do** keep all CSS and JS inline with the page's nonce, with no outside requests and no `url()` in CSS; draw icons
  as inline SVG and shapes such as the select chevron with gradients.
- **Do** turn off every transition and animation under reduced motion.

### Don't:
- **Don't** use yellow for decoration, headings, closed Jobs or past stops.
- **Don't** show the CONFIRMED stamp, or the stamp red, unless a confirmation was observed.
- **Don't** lay Jobs out as cards in columns; list them as rows by stage.
- **Don't** add shadows to rows, sections, the band or the rail.
- **Don't** load fonts, images or scripts from another site; any font must ship inside the package.
- **Don't** add points, streaks, badges or celebratory motion.
- **Don't** let hairlines (`line`) carry meaning on their own; they divide and nothing more.
