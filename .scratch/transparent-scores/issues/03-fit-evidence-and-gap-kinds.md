# 03: Fit evidence and two kinds of gap

**What to build:** Each Fit strength is backed by an evidence pair: the posting's own words next to the matching Fact
bank bullet. Each gap is labelled either "not in your CV" (a real gap) or "you may have it, but your Fact bank
doesn't prove it". See spec: Transparent scores (Fit score).

**Blocked by:** 01 (One explanation format)

**Status:** resolved

- [x] Strengths in the explanation carry a verbatim posting quote and a Fact bank bullet id that exists
- [x] Gaps carry one of the two kinds; a term listed in the Fact bank's skills or equivalents without proof is "unproven", a term absent everywhere is "not in your CV"
- [x] `gmj show` renders evidence pairs and gap kinds in plain words
- [x] Quotes that don't occur in the posting are never shown

## Comments

- 2026-11-24: merged in 2171dd7 from ticket commit 1e6b1d6; 196 tests green (5 new in tests/test_fit_evidence.py).
- components and strengths carry evidence [{quote, bullet_id}]; top-level gaps [{term, kind: not_in_cv|unproven}] on both scoring paths; quotes absent from the posting are dropped at scoring and again on read (fit_of).
- "Proof" = the bullet text names the term, or verified_equivalents lists an existing bullet id; tags don't count. Seniority/company/language strengths carry no evidence pairs (no bullet proves years or titles).
