# 01: One explanation format, starting with Fit (groundwork)

**What to build:** Scoring produces a structured explanation per Job and stores it with the Job. The CLI, the report,
and later the board, all render from it. This ticket does it for the Fit score:
- total and word band (Excellent / Strong / Possible / Low);
- components in plain words, each with weight and points earned;
- the top strengths and top lacking items;
- method (rules or AI) and caveats (what it cannot know).

`gmj show` and the daily report present it in plain words. See spec: Transparent scores (One explanation shape).

**Blocked by:** foundation 03 (Git repository with commit guard)

**Status:** resolved

- [x] Every evaluated Job stores a Fit explanation with total, band, components (label, weight, points), strengths, lacking items, method and caveats
- [x] Rules-based and AI-scored paths produce the same explanation shape, including strengths and lacking items
- [x] `gmj show` renders the explanation in plain words, with no internal codes
- [x] The daily report shows the band and the top strengths and lacking items for the best Jobs
- [x] Existing scores and stages are unchanged by this groundwork

## Comments

- 2026-11-24: merged in 9bb4bdd from ticket commit 7cfce4c; 191 tests green (9 new in tests/test_fit_explanation.py).
- Shape (JSON column jobs.fit_explanation; code in explanation.py: build_fit / fit_of / render_fit / BANDS): total, band (excellent|strong|possible|low), method (rules|ai), caveats [str], components [{key, label, weight, points, found [str], lacking [str]}], strengths / lacking (top 3) [{component, text}] (component null = unmet must-have).
- Extension points: ticket 03 adds evidence [{quote, bullet_id}] on components and strengths plus top-level gaps [{term, kind: not_in_cv|unproven}]; ticket 04 adds its own ats_explanation column via ADDED_COLUMNS in db.py; ticket 08 adds an inputs field.
- Fit.band() removed (band "potential" is now "possible"); AI prompt asks for component-tagged top_reasons/risks; old jobs get a derived explanation until rescored; gmj show still prints stage and CV decision codes (ticket 07 handles decision codes).
