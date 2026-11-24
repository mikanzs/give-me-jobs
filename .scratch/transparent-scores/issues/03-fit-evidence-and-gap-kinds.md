# 03: Fit evidence and two kinds of gap

**What to build:** Each Fit strength is backed by an evidence pair: the posting's own words next to the matching Fact
bank bullet. Each gap is labelled either "not in your CV" (a real gap) or "you may have it, but your Fact bank
doesn't prove it". See spec: Transparent scores (Fit score).

**Blocked by:** 01 (One explanation format)

**Status:** ready-for-agent

- [ ] Strengths in the explanation carry a verbatim posting quote and a Fact bank bullet id that exists
- [ ] Gaps carry one of the two kinds; a term listed in the Fact bank's skills or equivalents without proof is "unproven", a term absent everywhere is "not in your CV"
- [ ] `gmj show` renders evidence pairs and gap kinds in plain words
- [ ] Quotes that don't occur in the posting are never shown
