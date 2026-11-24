# 01: One explanation format, starting with Fit (groundwork)

**What to build:** Scoring produces a structured explanation per Job and stores it with the Job. The CLI, the report,
and later the board, all render from it. This ticket does it for the Fit score:
- total and word band (Excellent / Strong / Possible / Low);
- components in plain words, each with weight and points earned;
- the top strengths and top lacking items;
- method (rules or AI) and caveats (what it cannot know).

`gmj show` and the daily report present it in plain words. See spec: Transparent scores (One explanation shape).

**Blocked by:** foundation 03 (Git repository with commit guard)

**Status:** ready-for-agent

- [ ] Every evaluated Job stores a Fit explanation with total, band, components (label, weight, points), strengths, lacking items, method and caveats
- [ ] Rules-based and AI-scored paths produce the same explanation shape, including strengths and lacking items
- [ ] `gmj show` renders the explanation in plain words, with no internal codes
- [ ] The daily report shows the band and the top strengths and lacking items for the best Jobs
- [ ] Existing scores and stages are unchanged by this groundwork
