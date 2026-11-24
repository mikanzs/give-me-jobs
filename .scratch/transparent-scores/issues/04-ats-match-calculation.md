# 04: ATS match calculation

**What to build:** Each Job that passes Eligibility and the pre-filter gets an ATS match labelled "Estimate (±10)".
1. The AI extracts the posting's requirements as Must-haves or Nice-to-haves, each with a verbatim quote and a
   canonical skill. Synonyms collapse through the keyword taxonomy.
2. The AI rates each requirement against the Fact bank, citing bullet ids, as met, partly met, not met or unknown.
3. Guards turn invented evidence into unknown and drop quotes that aren't in the posting.
4. The percent uses the Workable-style formula, with an "up to" value when unknowns are met, and an A–D tier.
5. The requirement analysis is cached per posting.
6. With no AI configured, the result is a "Rough estimate (no AI)" from keyword coverage, with no tier.

`gmj show` and the report display it. See spec: Transparent scores (ATS match formula, No-AI fallback and cost).

**Blocked by:** 01 (One explanation format)

**Status:** ready-for-agent

- [ ] Percent = (2 × Must-haves met + 1 × Nice-to-haves met + half credit for partly met) ÷ maximum possible × 100, as a whole number; unknowns count as not met and produce the "up to" value
- [ ] Tier A–D follows the spec's boundaries
- [ ] Synonyms count once; repeating a keyword gives no extra credit
- [ ] A rating citing a bullet id not in the Fact bank becomes unknown; a quote not in the posting is dropped
- [ ] Requirement analysis is reused while the posting text is unchanged
- [ ] Jobs failing Eligibility or the pre-filter get no ATS match
- [ ] Without an AI: a keyword-coverage percent labelled "Rough estimate (no AI)" and no tier
- [ ] `gmj show` and the report label it "Estimate (±10)" and never as the employer's score
