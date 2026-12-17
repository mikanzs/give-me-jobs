# 05: "Your CV" after setup, design check and docs

**What to build:**
- **Placement:** once setup is done, "Your CV" stays obvious and reachable from the board: where the CV stands
  (file name, when it was imported, its readability) and the upload control. Shape it with `/impeccable shape`
  against DESIGN.md and `.impeccable/` before building.
- **Design check:** `/impeccable critique` and `/impeccable audit` on every new view (upload, reading, review,
  replace confirmation, Your CV), light and dark, 1366 and 390 wide, fictional data only.
- **Docs:** GLOSSARY (Fact bank: drawn from their CV by an import the candidate reviews; Finish setup checklist), the
  README's setup section, and the Finish setup Fact bank item's wording.

See spec: CV import (Implementation Decisions: Board placement; Further Notes).

**Blocked by:** 04

**Status:** resolved

- [x] "Your CV" reachable after setup
- [x] Screenshot review and Impeccable's detector (all views, light and dark, desktop and narrow)
- [ ] `/impeccable critique` and `/impeccable audit`: not run yet (the plugin wasn't loaded in the session)
- [x] GLOSSARY and README updated

## Comments

- **Placement** (done in 01): "Your CV" in the top bar's pages, before Preferences; the page shows the CV in use (file,
  since when, the readability check) above the upload, so where the CV stands is the first thing read.
- **Design check:** the `/impeccable` skill wasn't loaded in this session (the plugin was installed during it), so the
  critique and audit weren't run. Instead: Impeccable's own detector (`impeccable detect` on page.html) found 0
  anti-patterns, and its 11 advisory notes are all in styles that predate this spec (the documented dialog shadow,
  type sizes elsewhere). Screenshots of in use, the replace question, reading and the review, in light and dark, at
  1366 and 390 wide, fictional data only, led to three fixes: the page title took the base h2's small uppercase
  label (now like Latest search's), the CV's summary was in muted meta text (now body text), and readability lines
  wrapped under their mark on a phone (now a two-column row). The date reads in words.
- **Still to do with the Candidate:** run `/impeccable critique` and `/impeccable audit` on Your CV once the plugin is
  loaded (`/reload-plugins`).
