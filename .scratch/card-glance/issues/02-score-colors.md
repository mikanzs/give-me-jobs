# 02: Scores colored by chance

**What to build:** The Fit score and the ATS match are colored by their existing meaning:
- Fit: Excellent and Strong in bold green, Possible in yellow, Low in a soft red.
- ATS match: Tier A and B in bold green, C in yellow, D in a soft red; no tier stays neutral.

The board's JSON gives each score a plain `chance` (`high`, `medium`, `low`), and the page maps it to colors. Use the
same colors on cards (compact and expanded), Latest search rows and the card detail. The word and the tier stay in
the text. Contrast meets WCAG AA in light and dark.

Design check (see spec) on all three views and Latest search, both themes.

Also, found in 01's design check: the detail's ATS section shows a `docs/research/...` file path. Replace it with
plain words; no internal paths on the board.

See spec: Card at a glance (Score colors; Design check).

**Blocked by:** 01 (Compact cards that expand in place)

**Status:** resolved

- [x] Card, Latest search and detail JSON carry `chance` per score, derived from the band and the tier only
- [x] Colors match the chance everywhere; an ATS match without a tier is neutral
- [x] Text contrast is at least 4.5:1 in both themes
- [x] Design check done

## Comments

- Implemented in ticket commit 300066f; merged into `spec/card-glance` in merge commit c909f01. Suite 732 passed.
  Design check reviewed by the orchestrator. Cards and Latest search now also show the ATS tier.
