# Code review: spec/card-glance vs main (0cf2612), 2026-12-03

Two reviewers looked at the branch:
- **Standards:** checked it against CLAUDE.md, ADR-0001, the glossary, the conventions in the earlier reviews, and
  the code-smell baseline.
- **Spec:** checked it against the Card at a glance spec and tickets 01–04. It also compared Eligibility on main and
  the branch over 113 postings: 0 status differences.

The "Fix" lines are the orchestrator's decisions. One implementer applies every **fix**, on
`ticket/card-glance-review`.

## Standards

ADR-0001 and CLAUDE.md: no violation. The chance mapping and the "Posted …" wording are each built in one place.

**Hard breaches**
1. **`filters/location_tags.py` duplicates Eligibility beyond its term lists**, and one copy has already drifted.
   - Office detection (`:107`) lacks "in office".
   - The US-state regex (`:111`) is copied.
   - The evidence prefixes "Location on the posting: " and "The posting says: " are restated (`:93`, `:103`, and
     `pipeline.py:108`).
   - It imports the private `_snippet`, and `ABROAD_SAID` relies on `DESC_POSITIVE_WEAK[-1]`.
   - **Fix:** Eligibility exposes one public helper each for office/hybrid detection, US-state detection, the
     snippet, and the evidence prefixes, plus a named employer-of-record pattern. `location_tags`, Eligibility and
     `pipeline` all use them. The office copy must include "in office".
2. **`board/model.py::dropped` re-implements `wording.eligibility_evidence`.** `gmj show` (`cli.py:211`) and the
   board can then word the same Job differently. **Fix:** one function, used by both.
3. **Test helpers copied** (the "12 Nov 2026" formatter and month list) in `test_latest_search.py` and
   `test_posting_date.py`, also copying `model.MONTHS`. **Fix:** move them to `tests/helpers.py`, built on the
   product's own formatter.

**Smells (judgement calls)**
- **Two date formats the Candidate sees:** "12 Nov 2026" (posted) and "Nov 12, 2026" (`_day`, e.g. a follow-up).
  **Fix:** one format, "12 Nov 2026", everywhere on the board, from one function.
- **`board/location.py` runs `eligibility.check` twice per row.** **Fix:** compute it once.
- **`detail._fit` rebuilds the score summary.** **Fix:** reuse `model.fit_summary`.
- **`board/ats.py::_source` parses the citation format away from its writer.** **Fix:** put the parser next to the
  writer.
- **page.html:**
  - "percent · tier" is built twice, once by parsing server text;
  - "score · word" is built twice;
  - JS `posted()` splits server text on " · ";
  - the new `<style>` block lacks the `<!-- name -->` markers;
  - `--chance-high` duplicates `--good`.

  **Fix:** the JSON carries the parts the page needs (tier letter; posted date and age as separate fields); one
  helper each for the score text; markers on the style block; `--chance-high` reuses `--good` where it's identical.
- **`textutil.py:52` lost the space before `"-*•·"`.** **Fix.**
- **`test_score_colors.py`** restates Fit `WEIGHTS` and imports inside a function; **`test_posting_date.py::_found`**
  reuses a name earlier reviews asked to rename. **Fix** both.
- **`eligibility.py`'s `STATE` constant and the literal `"(a US state)"` both exist.** **Fix:** use the constant.

## Spec

**Implemented wrongly**
1. **Negated or excluded places still get tags.**
   - "Anywhere except US" → Remote: US and Remote: anywhere.
   - "We hire from anywhere except the US." → Remote: anywhere.
   - "Not open to candidates in Brazil." → National and Remote: Brazil.

   **Fix:**
   - A place that is excluded or negated ("except", "excluding", "not open to", "outside of", "no …") never gets a
     tag.
   - "Anywhere except X" is still Remote: anywhere minus X: no tag for X.
   - Table tests for each.
2. **"Remote work from anywhere in LATAM" also gets Remote: anywhere.** **Fix:** "anywhere in <region>" tags only
   that region.

**Missing or partial**
- **`gmj add` can't take a posting date** ("unless one is given"). **Fix:** `gmj add <url> --posted YYYY-MM-DD`,
  validated.
- **Lever's `createdAt` is creation, not publication.** Lever's public API has no publication date. **Accepted:**
  documented in the source as the closest date.
- **No test checks that a US-only Job has no card.** **Fix:** add one through the board JSON.
- **The card carries `aria-expanded` without a button role.** **Fix:** give the card `role="button"`, or move the
  toggle onto an inner button. Keyboard behaviour stays as it is.

**Not asked for, accepted**
- Eligibility evidence and note strings reworded, and evidence recomputed at read time. Ticket 04 asked for
  plain-words evidence, and the verdicts are unchanged (0 differences over 113 postings). **No change.**
- Tags in Latest search rows, the ATS tier on cards, the research-note citation wording and "AI scoring". These are
  covered by the spec's "same everywhere" and "no internal codes". **No change.**
- **"Remote - Brazil" counts as National even from a foreign employer.** The Candidate defined it as "by where the
  employer hires", and a role open only in Brazil is hired in Brazil. **No change.**
- **"Remote, Mexico" gets no tags,** because Eligibility treats it as another country (INELIGIBLE). That is unchanged
  from main and out of scope. **No change** (tell the Candidate).

## Resolution

All **Fix** items were applied on `ticket/card-glance-review` (473e906 spec fixes, d455362 standards fixes) and
merged as 68e2f18. Suite: 798 passed (776 before), run by the implementer and again by the orchestrator. Eligibility
verdicts are unchanged, and 3 more cases are pinned in test_filters.

**JSON changes:** `posted` is now `{date, age}`, and the ATS tier reads "Tier C" everywhere.

**Found, left for a follow-up** (Eligibility rules are out of scope here): "Not open to candidates in Brazil."
still reads "Hires where you live". It now gets no tags.
