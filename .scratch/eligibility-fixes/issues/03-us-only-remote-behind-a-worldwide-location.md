# 03: A "Remote - USA" posting reads as eligible when its location field says "Anywhere in the World"

**Found:** by the Candidate on the board (2026-12-05). About 20 stored Jobs, almost all from We Work Remotely, whose
location field is the board's generic label "Anywhere in the World".

**Problem:** the location field wins over the posting's own words. `check()` sees "Anywhere in the World" (a global
term), finds no `HARD_NEGATIVE` match, and returns ELIGIBLE with "The description names no country restriction".
But the description starts with the real location line, which no rule reads:
- "Remote - USA", "Remote US", "Remote, USA", "US - Remote", "United States - Remote", "-REMOTE, USA-"
- "Location: Remote, USA", "Remote, Any, United States, AMER"
- "Remote Canada | Remote United States", "Remote within Canada or United States"
- "EMEA - Remote, UNITED STATES - Remote" (no LATAM anywhere)
- "someone located in the U.S.", "work remotely from anywhere in the US"

A second gap makes it worse: in `pipeline.evaluate`, the AI's "no" verdict only overrides LIKELY or UNCLEAR, never a
rules ELIGIBLE, so the AI can't catch these either.

**What to build:**
- A generic location field (`GLOBAL_TERMS`) is weak evidence: when the description names where the role is remote and
  that place is only other countries or regions (US, Canada, EMEA…), the verdict is INELIGIBLE with the posting's
  words as evidence ("Only hires in: United States").
- A description that names Brazil, LATAM or the Americas alongside the US ("Remote - US or LATAM", "AMER") stays
  ELIGIBLE or LIKELY. Mentions that are not about where the role is ("US$ 755 million", "US-based stakeholders",
  "travel to the USA", "US Pay Range", "US Applicants: …" legal notices, "headquartered in NYC") never exclude.
- Decide whether the AI's "no" may lower a rules ELIGIBLE that rests only on a generic location field. Record the
  choice in the ticket's Comments.
- Stored Jobs keep their old verdicts until evaluated again. Give a way to re-run the rules-only eligibility check over
  stored Jobs that are not past applying (no AI calls), and say what changed. Jobs past applying keep theirs.
- Table tests with fictional postings for every phrasing above, both sides. All other existing verdicts stay pinned.

**Blocked by:** 02 (same file, same rules)

**Status:** resolved

## Comments

- 2026-12-05 5373829: `eligibility.placed_elsewhere` reads the posting's location line; with a generic location field
  it gives INELIGIBLE ("Only hires in: …", with the posting's words), or LIKELY when the line also names Brazil, LATAM
  or AMER, or the posting hires there or anywhere. `gmj recheck-eligibility` (`App.recheck_eligibility`) re-runs the
  rules over stored Jobs, no AI.
- **Decision (AI "no"):** the AI's "no" may lower an ELIGIBLE that rests only on a generic location field
  (`Eligibility.location_field_only`), to INELIGIBLE, as it already lowers LIKELY and UNCLEAR. Such an ELIGIBLE has no
  more evidence than a LIKELY, and boards write that label whatever the posting says. An ELIGIBLE backed by the
  posting's own words is never lowered by the AI.
- Review fixes (`../review.md`) in 6826ffb.
