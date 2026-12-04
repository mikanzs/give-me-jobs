# Code review: spec/more-sources vs main (73bc923), 2026-12-03

Two reviewers looked at the branch:
- **Standards:** checked it against CLAUDE.md, ADR-0001, the glossary, the conventions in the earlier reviews, and
  the code-smell baseline.
- **Spec:** checked it against the More sources spec, tickets 01–05 and `docs/research/job-sources.md`.

The "Fix" lines are the orchestrator's decisions. One implementer applies every **fix**, on
`ticket/more-sources-review`.

## Standards

ADR-0001 and CLAUDE.md: no breach. Fixtures use fictional companies; shared defaults only in `config/settings.yaml`.

**Hard breaches**
1. **One place for each wording.** The guide's label and address are written out in `preferences.py:359`, though
   `board/guide.py:12-13` defines `HREF`/`LABEL`. The heading `"## Sites the agent can't read"` is repeated in
   `guide.py`, `tests/test_manual_sites_guide.py` and `tests/test_jobspresso.py`.
   **Fix:** move the label, address and heading to `wording.py`; `preferences.py`, `board/guide.py` and the tests
   use them (tests may call `guide.section`).
2. **Shared test helpers live in `tests/helpers.py`.** "Only this source on" is copied three times
   (`_only_jobspresso`, `_only_product_jobs_anywhere`, `_only_working_nomads`); "the sources field" four times;
   `_section` re-implements `guide.section`.
   **Fix:** one `only_source(workspace, name)` and one `sources_field(board)` in `tests/helpers.py`; tests use
   `guide.section`.

**Smells (judgement calls)**
3. **Duplicated Code:** the "keep only Product roles" check in `jobspresso` and `workingnomads`.
   **Fix:** one `_is_product(title, categories)`, also fixing Spec a3.
4. **Shotgun Surgery:** `wording.JOB_SITES` restates the keys of `remote_boards.BOARDS`.
   **Fix:** derive one from the other if it creates no import cycle; otherwise leave it and say why.
5. **HTML read by regex on Tailwind class names** (`PJA_CARD`): a site redesign silently gives "ok, 0 roles".
   **Fix:** a page that yields no cards is reported as a failed source for that Run ("page layout not
   recognised"), not as 0 roles.
6. **Mysterious Name:** `DC, CONTENT, WP` namespace constants. **Fix:** clearer names.
7. Stray blank lines before `ats_boards.posting`. **Fix.**
8. Hand-rolled markdown renderer in `board/guide.py`: documented, escaping correct, CSP tight. **No change.**
9. Broad `except Exception` in `_with_full_posting`: same as the existing pattern. **No change.**
10. `_posted` uses `date.today()` with no time seam: the repo does this widely. **No change.**
11. `Field.link` as an unnamed `(label, href)` tuple. **No change** (one use).

## Spec

**Missing or partial**
- a1. **Techstars is described three ways** (research summary "On hold", per-site verdict still "add, low
  priority", ticket "left out", README "manual"). **Fix:** the research file's row and verdict say "Manual: its
  terms ban bots (found 2026-12-03)", matching the README.
- a2. **Research rows contradict the spec's Decisions:** We Work Remotely still "The Candidate decides", Apply
  Chill "Add once Apply Chill agrees". **Fix:** "Removed: applying needs a paid plan (the Candidate, 2026-12-03)"
  and "Manual only (the Candidate's choice)".
- a3. **Jobspresso's category test is a substring**, so "Product Design" / "Product Marketing" pass.
  **Fix:** a category counts only when it names product management (e.g. "Product", "Product Management"), via
  `_is_product` (Standards 3). Test it.
- a4. **A saved `weworkremotely` switch is never cleaned up**, and `_switches` merges it, so it could satisfy
  "keep at least one source on". **Fix:** Preferences ignores and drops source keys that are no longer offered.
  Test it.

**Scope creep**
- The eligibility-fixes ticket file came in with d500c62: the orchestrator's commit. **No change.**
- The board's guide route: justified (no git remote to link to). **No change.**
- `gmj add` now asks Ashby with `includeCompensation`, as the board adapter already does. **No change.**

**Implemented but likely wrong**
- c1. **Product Jobs Anywhere's region chips override the hiring system.** "LATAM | Hybrid, New York" reads as
  Eligible because any LATAM term wins and `workplace` is forced to remote. **Fix:** when the hiring system's
  posting is read, its location and workplace are the Job's; the chips become tags. Without it, the chips stay the
  location and workplace stays remote. Show "NA" as "North America". Test the hybrid case.
- c2. **Estimated dates:** "an hour ago" gives no date, so the freshness filter skips it. **Fix:** hours and
  minutes mean today; test hours and a year. The "latest date the words allow" rule stays (noted in ticket 03).

## Also seen (not from this spec)
- On narrow screens the hiring-system dropdowns in Companies to watch are cut off ("Greenh…"). For a later ticket.

## Resolution

2026-12-03: every **Fix** applied in 59a32db (merged 8fb57b7). Verified by the orchestrator: personal-data scan of main...spec clean; full suite 826 passed. No-change items stay as decided. Open: the narrow-screen dropdown cut-off in Companies to watch (later ticket).
