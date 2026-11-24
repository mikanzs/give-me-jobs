# Spec: Transparent scores — Fit score explained, ATS match estimated honestly

Status: ready-for-agent
Order: 2 of 3 (depends on Foundation; the Job board displays what this spec produces)

## Problem Statement

The Candidate sees a single Fit number per Job. Its reasons are buried in a terminal command, and its weights and
"preferred industries" are written into the code for one specific person and profession, so nobody else can make it
reflect their priorities.

The only number comparing the CV with a posting is raw keyword coverage. Research into how real applicant tracking
systems work (see the ATS candidate-matching research note) shows that this is not how they judge candidates:
- the systems that score compare the posting's requirements with what the CV proves, and keyword repetition doesn't
  help;
- automatic rejection comes from Knockout questions, not from the score;
- a CV that can't be parsed goes unscored rather than rejected.

So the Candidate can't tell how an employer's system is likely to read their CV, whether a Tailored CV actually
helps, or whether a single knockout answer will sink an application. A number without its reasons isn't
trustworthy.

## Solution

Every evaluated Job gets two separate numbers that are never blended, each with an explanation the Candidate can
follow down to quotes:

- **Fit score:** is this Job right for me? Shown as a whole number with a plain word (Excellent / Strong / Possible
  / Low), the top strengths and what's lacking, and a breakdown per component: weight, points earned, the posting's
  words next to the matching Fact bank bullet, gaps split into "not in your CV" versus "not proven in your Fact
  bank", how it was calculated, and what it can't know. Weights and preferred industries become Preferences.
- **ATS match:** how would this CV read to the employer's system?
  - Always labelled **Estimate (±10)**.
  - The percentage is requirement coverage: Must-haves weigh 2, Nice-to-haves weigh 1, partly met earns half
    (Workable's published formula). Unknowns are shown separately as an "up to" range.
  - An A–D tier appears alongside, using Workday HiredScore's logic.
  - Three checks are shown separately and never averaged in: Knockout check, title & seniority, CV readability.
  - When the Job's system is known, its ATS model shapes the estimate and labels it in that system's own vocabulary.
  - It shows before → after tailoring, and the decision whether to tailor is based on this same number.
  - With no AI configured it degrades to a clearly labelled rough estimate.

## User Stories

**Fit score**

1. As a Candidate, I want each Job's Fit score as a whole number with a plain word (Excellent / Strong / Possible / Low), so that I can judge it at a glance.
2. As a Candidate, I want the top things that are strong and the top things that are lacking for each Job, so that I see why without opening anything.
3. As a Candidate, I want each Fit component in plain words with its weight and the points it earned, so that I can see how the number adds up.
4. As a Candidate, I want each strength backed by the posting's own words next to my matching Fact bank bullet, so that I can check the evidence myself.
5. As a Candidate, I want missing items labelled either "not in your CV" or "you may have it, but your Fact bank doesn't prove it", so that I know whether I have a real gap or just need to add proof.
6. As a Candidate, I want to know whether a score came from rules or from the AI and what it cannot know (recruiter judgement, other applicants, referrals), so that I don't over-trust it.
7. As a Candidate, I want to set the Fit weights in my Preferences, so that the score reflects what matters to me.
8. As a Candidate, I want to set my preferred industries and signals in my Preferences, so that my favourite sectors count without editing code.
9. As a Candidate, I want weights that don't add up to 100 to be scaled automatically, with the scaled values shown, so that a typo can't produce nonsense scores.
10. As a maintainer, I want the shared defaults to contain no one's personal preferred industries, so that new candidates start neutral.

**ATS match: the number**

11. As a Candidate, I want an ATS match percentage per Job labelled "Estimate (±10)", so that I read it as a guide, not a verdict.
12. As a Candidate, I want the posting's requirements split into Must-haves and Nice-to-haves, each with the posting's own words, so that I see what the employer actually asked for.
13. As a Candidate, I want each requirement rated met, partly met, not met or unknown, with the Fact bank evidence for each rating, so that every point of the score is traceable.
14. As a Candidate, I want synonyms counted as one requirement and repetition never rewarded, so that the estimate matches how modern systems behave and doesn't push me to stuff keywords.
15. As a Candidate, I want unknown requirements shown as an "up to" range (for example "64%, up to 72% if the unknowns are met"), so that I see what clarifying them could change.
16. As a Candidate, I want an A–D tier next to the percentage, so that I see it the way most real systems present candidates.
17. As a Candidate, I want the estimate never to credit a skill that isn't in my Fact bank, so that it can't flatter me with invented facts.
18. As a Candidate, I want the estimate never to claim it is the employer's real score, and never to say a low number means rejection, so that I'm not misled.

**ATS match: separate checks**

19. As a Candidate, I want a Knockout check (pass / fail / unknown) based only on my Application answers and the Job's Eligibility, so that I see what could auto-reject me.
20. As a Candidate, I want a failed knockout to read "likely auto-rejected if this employer set that question", so that the uncertainty is explicit.
21. As a Candidate, I want each unknown knockout to point to the Application answer I need to give, so that I can resolve it in one step.
22. As a Candidate, I want a title & seniority check (aligned / stretch / mismatch) that uses my CV titles exactly as written, so that I see whether my level matches.
23. As a Candidate, I want a CV readability check (one column, no tables or text boxes, no images, contact details outside headers and footers, accepted format, file size) framed as "risk of not being scored", so that I fix layout problems before they cost me.
24. As a Candidate, I want those three checks shown separately and never averaged into the percentage, so that one big risk isn't hidden by a good average.

**ATS match: the employer's system**

25. As a Candidate, I want to see which applicant tracking system the employer uses and whether that system scores candidates at all, so that I know how much the estimate matters for this Job.
26. As a Candidate, I want the estimate to follow the documented rules of the employer's system when it is known, so that it is as close to reality as public facts allow.
27. As a Candidate, I want the estimate expressed in that system's own vocabulary when it has one (for example "on Greenhouse this would likely show as Good"), so that I understand it the way the recruiter would see it.
28. As a Candidate, I want a clear "partly unverified" or "general rules" note when a system's behaviour couldn't be verified or can't be simulated (such as ranking against other applicants), so that I know the limits.
29. As a Candidate, I want legitimate tips for the employer's system (cover Must-haves truthfully in standard terms, answer knockouts accurately, keep the CV parseable, fill in the platform's own experience and skills fields where that matters), so that I can improve my chances honestly.
30. As a maintainer, I want each system's model kept as data that cites the research note, so that it can be updated when vendors change without touching code.

**Tailoring and decisions**

31. As a Candidate, I want to see the ATS match before and after tailoring (for example "64% → 82%"), so that I know whether a Tailored CV earns its keep.
32. As a Candidate, I want the agent's decision to use my CV as-is, lightly optimise it, write a custom version or ask me to review it to be based on the same ATS match I see, so that the number and the decision never disagree.
33. As a Candidate, I want those decisions shown in plain words rather than internal codes, so that I understand them.

**Without AI, cost and freshness**

34. As a Candidate with no AI configured, I want a "Rough estimate (no AI)" based on keyword coverage instead of nothing, so that the tool stays useful.
35. As a Candidate on a subscription, I want each Job's requirements analysed once and reused until the posting changes, so that daily Runs don't burn my usage limit.
36. As a Candidate, I want ATS match computed only for Jobs that pass the Eligibility filter and the cheap pre-filter, so that the AI is spent where it matters.
37. As a Candidate, I want scores recomputed when my Fact bank, Application answers or Preferences change, so that what I see is never stale.
38. As a Candidate, I want `gmj show` and the daily report to present the same explanations as the board, so that every place tells the same story.

## Implementation Decisions

**One explanation shape, rendered everywhere**
- Scoring produces a structured explanation per Job. The CLI, the report and the board all render from it.
- The Fit explanation contains:
  - total, band, method, caveats;
  - components, each with key, plain-language label, weight, points earned, and evidence pairs (a posting quote with
    a Fact bank bullet id);
  - the top strengths and top lacking items;
  - gaps, each marked either not-in-CV or unproven.
- The ATS match explanation contains:
  - percent, an "up to" percent, tier, method (AI or rough), and the ±10 caveat;
  - requirements, each with kind, canonical skill, posting quote, rating and evidence bullet ids;
  - the knockout, title and readability checks;
  - the employer's system, its native label, its verification status and tips;
  - the before and after percentages.
- Both explanations are stored with the Job in the tracker as new fields. Requirement analysis is cached against a
  hash of the posting text.

**Fit score**
- Component weights and preferred signals move from code into Preferences.
- The shared defaults keep today's weights and an empty preferred-signals list. The Candidate's current list moves to
  their local Preferences override.
- Weights are scaled to 100 when they don't add up, and the scaled values are reported.
- Strengths and lacking items are derived deterministically from the components and gaps, so the rules-based and
  AI-scored paths look the same.
- The component set stays Product-Management-shaped for now, but the labels come from data so other professions can
  be added later.

**ATS match formula**
- The AI extracts requirements as Must-have or Nice-to-have, each with a verbatim posting quote and a canonical skill
  normalised through the keyword taxonomy, so synonyms collapse into one requirement.
- The AI then rates each requirement against the condensed Fact bank, citing bullet ids.
- Guards:
  - a rating that cites a bullet id not in the Fact bank becomes unknown;
  - a quote that doesn't occur in the posting is dropped.
- Percent = (2 × Must-haves met + 1 × Nice-to-haves met + half credit for partly met) ÷ maximum possible × 100,
  rounded to a whole number.
- Unknowns count as not met in the percent and are reported as "up to" the percent if met.
- Tier:
  - A: every Must-have met and more than half the Nice-to-haves (or every Must-have met when the posting lists no
    Nice-to-haves);
  - B: every Must-have met;
  - C: more than half the Must-haves met;
  - D: otherwise.

**Separate checks**
- **Knockout:** requirements classified as knockouts (work authorization, country or timezone, language, licence or
  certification, on-site or relocation, minimum years) are resolved only from Application answers and the Job's
  Eligibility result. A null answer means unknown, and links to that answer.
- **Title & seniority:** compares the posting's title and seniority with the Fact bank's verbatim titles and years
  of experience.
- **CV readability:** reuses the existing parsing checks and adds file-size and format limits taken from the
  employer system's ATS model.

**ATS models as data**
- One entry per system: Greenhouse, Lever, Ashby, Workable, Workday, SmartRecruiters, iCIMS, Gupy, plus a general
  model.
- Each entry records:
  - whether the system scores, and how (percent, tier, stars, ranking);
  - the mapping from percent and tier to its native label;
  - which inputs count (for example whether form answers feed the match);
  - file limits;
  - tips;
  - verification status;
  - the research citation.
- When the Job's system is unknown or unmodelled, the general model applies. Systems that rank against the applicant
  pool use the general model with a note.

**Tailoring decision**
- The existing decision (use as-is / light optimisation / custom CV / manual review) is re-based on the ATS match: the
  percent, unmet Must-haves that could be truthfully surfaced, and readability failures.
- Candidate-facing text uses plain words.
- After a Tailored CV is built, the ATS match is recomputed on it to give the "after" value.

**No-AI fallback and cost**
- Without an available AI, the percent is keyword coverage from the taxonomy, labelled "Rough estimate (no AI)", with
  no tier. Knockout, title and readability checks still run because they're rule-based.
- ATS match runs only for Jobs past Eligibility and the heuristic pre-filter.
- Requirement analysis is reused until the posting hash changes. Ratings are recomputed when the Fact bank,
  Application answers or Preferences change.

## Testing Decisions

- **Good tests** assert what the Candidate would see in the stored explanation and its rendering: numbers, tiers,
  labels, which evidence is shown. They never assert prompt wording or internal call order. The AI is always faked
  with fixed requirement and rating payloads.
- **Seam 1: the agent's core against a throwaway workspace** with the fictional example candidate. Tests:
  - the formula and the "up to" range on a fixed set of ratings;
  - tier boundaries;
  - synonym collapse and repetition giving no extra credit;
  - a rating citing an unknown bullet id becoming unknown;
  - a quote not in the posting being dropped;
  - a knockout with a null answer reporting unknown with a link, and with a "no" answer reporting a failure phrased
    as conditional;
  - the Greenhouse model producing the native label, iCIMS falling back to the general model with a note, and an
    unknown system using the general model;
  - before → after values after tailoring;
  - the tailoring decision agreeing with the ATS match;
  - the no-AI path producing a labelled rough estimate with no tier;
  - changed Preferences weights changing the Fit score;
  - strengths and lacking items present on both scoring paths;
  - cached requirement analysis being reused when the posting is unchanged.
- **Rendering:** `gmj show` output contains the explanation in plain words and no internal decision codes.
- **Prior art:** the existing heuristic and CV-assessment tests in the pipeline tests, and the fake-AI tests that
  prove the fabrication guard.

## Out of Scope

- Displaying the scores in the board (Job board spec). This spec ends at stored explanations, the CLI and the report.
- Fit components for professions other than Product Management.
- Knockout logic for countries other than Brazil.
- Live verification of whether a specific employer has turned on AI matching.
- Simulating rankings relative to other applicants.

## Further Notes

- Facts behind the ATS models come only from the ATS candidate-matching research note, which cites vendor
  documentation. Mark anything it lists as unverified as unverified in the model too.
- The "75% of CVs are rejected by bots" claim has no primary source and must never appear in the product.
- Transparency is a hard requirement from the Candidate. If a number can't be explained, don't show it.
