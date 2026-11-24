# How ATS platforms match, filter and rank candidates

**Date:** 2026-11-23
**Question:** How do Greenhouse, Lever, Ashby, Workable, Workday Recruiting, SmartRecruiters, iCIMS and Gupy parse, filter, score or rank candidates? Which of them compute something like a "match %"? What should `gmj` model so its estimate is honest and close to reality?

**Sources.** Vendor docs, help centers, API docs, vendor-published bias audits and one court record.
- *(snippet only)* means the claim was seen only in a search excerpt of the vendor's own page, because the page could not be fetched. The Lever help center renders client-side, and the iCIMS docs are behind a login.
- **unverified** means there is no primary source for the claim.

## Bottom line

- **A real number exists on only three platforms.**
  - Workable Agent: a score out of 100 with a published formula ([Workable](https://help.workable.com/hc/en-us/articles/38381544828695-Using-the-Workable-Agent)).
  - Lever Talent Fit: marketed as "percentage-based" ([Lever](https://www.lever.co/ai-features)).
  - Ashby: an optional "AI Job Criteria Met Percentage" column ([Ashby](https://docs.ashbyhq.com/ai-assisted-application-review)).

  The others show tiers or a sort order: Greenhouse (Strong to Limited), Workday HiredScore (A to D), SmartRecruiters (stars or levels), iCIMS (relative tiers) and Gupy (a ranked list).
- **Matching is opt-in or an add-on almost everywhere**, so a candidate can't tell whether a given employer uses it.
- **The inputs are converging.** Platforms compare requirements, either set by the recruiter or taken from the job description (JD), against parsed CV evidence: skills, experience and years, titles, education, certifications and languages. They match with LLMs or semantic models, not by counting keywords. Greenhouse, Lever, Workable and Gupy all say this explicitly.
- **Auto-rejection comes from recruiter-configured knockout rules on application answers, not from the AI score.** Typical rules cover work authorization, location and licences. Greenhouse, Ashby, Gupy and SmartRecruiters say their AI never rejects anyone. The one exception is Workable's optional auto-disqualify, which is off by default.
- **A parse failure usually means the CV is not scored, not that it is rejected.** Greenhouse shows "Needs manual review", Ashby marks it "skipped", and HiredScore assigns no grade.
- **What `gmj` should model:**
  - a separate knockout gate with pass / fail / unknown results;
  - a headline of weighted requirement coverage (must-have = 2, nice-to-have = 1, partial = half, normalized to 100, as in Workable's formula);
  - a tier from A to D, following HiredScore's logic, plus a count of unknowns;
  - title alignment and parsing health reported separately;
  - and never present the number as the employer's real score.
- **"75% of resumes are rejected by ATS robots" has no primary source.** It traces to Preptel, a defunct job-search services firm, with no methodology. The closest primary evidence is a 2021 HBS/Accenture survey: 88% of employers agree that qualified people are "vetted out" because of rigid criteria. That is employer opinion, not a measured rejection rate.

## Comparison

| Platform | Automatic score/ranking? (feature) | Default or add-on | Main inputs | Auto-reject? | Parsing notes |
|---|---|---|---|---|---|
| Greenhouse | **Talent Matching**: Strong / Good / Partial / Limited / Needs manual review | Real Talent add-on; admin enables; first review stage only | Recruiter calibration: weighted skills, optional years, titles, industry; resume only | AI no; **Auto-Reject** rules on question answers | .doc/.docx/.pdf/.rtf/.txt; won't parse files over 2.5 MB; columns, tables, headers and images break it |
| Lever | **Talent Fit**: "percentage-based" score + ranking (label in help docs, *snippet only*) | Listed as built-in; per-job toggle *(snippet only)* | JD vs resume: skills, experience, education | AI no; workflow auto-archive on form answers *(snippet only)* | docx/PDF/RTF/HTML/ODF *(snippet only)*; images not parsed |
| Ashby | **AI-Assisted Application Review**: Meets / Does not meet / Unknown per criterion; optional % met column | Admin opt-in; all plans; credits | Recruiter criteria vs resume or profile | AI no; **auto-reject** on answers, including location | Formats **unverified**; unreadable → "skipped" |
| Workable | **Workable Agent**: 0 to 100, published formula | Basic screening on all plans; Agent uses credits or add-on | Must-haves / nice-to-haves / disqualifiers; CV + profile + answers | **Optional** auto-disqualify (off by default); Yes/No knockouts | pdf/doc/docx/rtf/html/odt, 5 MB |
| Workday | **HiredScore** grades A to D (Spotlight) | Customer-enabled | Basic vs preferred qualifications vs parsed resume (LLM since Aug 2026) | Grades no; condition rules auto-decline | No grade if no resume or unsupported format; avoid images |
| SmartRecruiters | **SmartAssistant** (5 stars); **Winston Match** (1 to 4 stars, Very High to Low) | SmartAssistant is a paid add-on | ESCO-normalized skills from JD vs CV; sub-scores for skills, experience, education | AI no; **knock-out** answers | Formats **unverified** |
| iCIMS | **Candidate Ranking (Role Fit / Job Fit)**, relative tiers | Add-on *(snippet only)* | Skills and experience vs JD | AI no; knockouts **unverified** | **Unverified** (login-walled) |
| Gupy | **Ordenação com Agentes de IA** (ranked list + explanation) | Applies unless the company picks another sort | *Experiência* + *Habilidades* fields, weighted company criteria, tests | AI no; **critérios eliminatórios** reject immediately | PDF/doc/docx only autofill the profile; 1 column, no images |

## Greenhouse

- **Feature.**
  - Talent Matching assigns "Strong," "Good," "Partial," "Limited," or "Needs manual review." Candidates are grouped by tier, then ordered by application date, and recruiters can override a tier ([GH](https://support.greenhouse.io/hc/en-us/articles/41396009937307-Talent-Matching)).
  - It is part of the Real Talent add-on ([GH overview](https://support.greenhouse.io/hc/en-us/articles/41131886674075)). "it does not calculate match scores until a Site Admin turns on the AI functionality" ([GH setup](https://support.greenhouse.io/hc/en-us/articles/48563080657435-Talent-Matching-setup)).
- **Inputs.**
  - A recruiter "calibration" weights the skills, and Greenhouse recommends 4 to 6. Years of experience, job titles and industry are optional.
  - Matching "compares related terms on each resume to the calibrated skills." Several terms can map to one skill, so more matched terms don't necessarily mean a higher score ([GH overview](https://support.greenhouse.io/hc/en-us/articles/41131886674075)).
  - "structured application form data is not included." Greenhouse uses fine-tuned LLMs plus OpenAI and embeds skills and titles for semantic matching ([GH data FAQ](https://support.greenhouse.io/hc/en-us/articles/41131616864283-Talent-Matching-Data-Processing-FAQ)).
- **Auto-reject.**
  - "Talent Matching does not auto-reject or auto-advance any candidate" ([GH overview](https://support.greenhouse.io/hc/en-us/articles/41131886674075)).
  - Application Rules (Plus/Pro tiers) offer **Auto-Reject** based on answers to custom questions. Auto-reject beats auto-advance when both fire ([GH rules](https://support.greenhouse.io/hc/en-us/articles/203105595-Application-Rules-Overview)).
  - Warden AI audits Talent Matching on a recurring basis ([GH bias statement](https://www.greenhouse.com/bias-audit-statement)).
- **Parsing.**
  - Uploads can be up to 100 MB ([GH file types](https://support.greenhouse.io/hc/en-us/articles/360052218132-Supported-file-types-for-resumes-and-cover-letters)), but "Greenhouse Recruiting can't parse resumes larger than 2.5MB."
  - Documented failure causes: spaced-out letters; graphics or word art; image files; "Complex layouts, columns, or tables"; contact details in headers, footers or text boxes; inconsistent sections; abbreviated titles ([GH unsuccessful parse](https://support.greenhouse.io/hc/en-us/articles/200989175-Unsuccessful-resume-parse)).
- **Candidate guidance.** A January 2025 Greenhouse post says keyword "stuffing" is not needed ("This isn't the case with Greenhouse"). It also says "Over 50% of roles are set to send you an email if your application is auto-rejected" ([GH blog](https://my.greenhouse.com/blogs/what-really-happens-after-you-apply-for-a-job)). The same post says "AI doesn't score or rank applications," which is out of date given Talent Matching.

## Lever

- **Feature.**
  - "Talent Fit uses a percentage-based AI-powered score"; "Scores reflect how closely a candidate's skills align with the job description." Lever adds that "Recruiters always have the final say" ([Lever](https://www.lever.co/ai-features)).
  - It ranks candidates with explanations and gaps, and Lever contrasts this with basic keyword matching ([Lever, Jun 2025](https://www.lever.co/levers-ai-innovations-are-here/)).
- **Help center *(snippet only)*.**
  - Candidates are "labeled with 'Talent Fit'"; the feature is English-only and re-runs when the JD or resume changes ([help](https://help.lever.co/hc/en-us/articles/26828963215645)).
  - It uses only the education, skills and experience that the JD calls necessary, and scores each candidate independently ([AI brief](https://help.lever.co/hc/en-us/articles/28081525270685)).
- **Auto-reject *(snippet only)*.** A "Knock out candidates" workflow recipe auto-archives candidates based on form answers ([recipes](https://help.lever.co/hc/en-us/articles/20087246036893)).
- **Parsing.** "image files are _not_ supported and will not be successfully parsed" ([Lever API](https://hire.lever.co/developer/documentation)). The format list and the 10 MB limit are *(snippet only)* ([parsing](https://help.lever.co/hc/en-us/articles/20087345054749), [upload](https://help.lever.co/hc/en-us/articles/20087357076253)).

## Ashby

- **Feature.**
  - The AI gives meets / does not meet / undecided per criterion, with its reasoning. Criteria are written by recruiters or suggested by the AI from the JD.
  - An optional "AI Job Criteria Met Percentage" column is available. If there is no resume, the AI uses the profile's work history and education.
  - It is admin opt-in, "available on all Ashby plans," and metered by credits ([Ashby docs](https://docs.ashbyhq.com/ai-assisted-application-review)).
  - An unreadable resume is marked "skipped," and "it is up to the reviewer to advance or reject." PII is redacted before the models see it ([launch, Sep 2024](https://www.ashbyhq.com/blog/product/ai-assisted-application-review)).
- **Bias audit (FairNow, Aug 2024, NYC LL144 method).**
  - The product "does not aggregate individual applicant-criteria outcomes into applicant-level scores." The later percentage column changes this.
  - 11.4% of criteria came out "uncertain."
  - Roughly 64 to 74% of criteria were rated "meets," and no group fell below the 80% ratio ([audit PDF](https://www.ashbyhq.com/downloadables/ashby-bias-audit-08-2024.pdf)).
- **Auto-reject.** Rules on answers (Equals, Contains, "Similar to", And/Or/Not) can "automatically reject candidates located outside of the targeted area." They run only at submission ([Ashby auto-reject](https://docs.ashbyhq.com/auto-reject-applications)).

## Workable

- **Formula.**
  - "Nice to have = 1 point," "Must have = 2 points," "Partially met: half the points," "normalized to 100%."
  - Statuses: Met, Partially met, Not met, Disqualifying, and Unknown ("insufficient information").
  - Inputs: "CV, ATS profile, application form questions and candidate custom fields."
  - The legacy Screening Assistant "has been replaced," and jobs that haven't been upgraded get no scores ([Workable Agent](https://help.workable.com/hc/en-us/articles/38381544828695-Using-the-Workable-Agent)).
- **Packaging.** The free screening assistant uses 7 categories. The Agent uses 14, adding location, work authorization and compensation ([Workable, Mar 2026](https://resources.workable.com/workable-agent)). Workable says its screening goes "beyond simple keyword matching" ([2024](https://resources.workable.com/backstage-at-workable/screening-assistant)).
- **Auto-reject.**
  - Auto-disqualify "is off by default." Knockout failures are auto-disqualified ([getting started](https://help.workable.com/hc/en-us/articles/41050763193623-Getting-started-with-the-Workable-Agent)).
  - Knockouts are Yes/No only and trigger on "No," and "the candidate does **not** know" ([knockouts](https://help.workable.com/hc/en-us/articles/115012238688)).
- **Parsing.** ".pdf / .doc / .docx / .rtf / .html / .odt", up to 5 MB ([file types](https://help.workable.com/hc/en-us/articles/115012238108-What-types-of-files-can-be-uploaded-on-the-application-form)).

## Workday Recruiting (HiredScore)

- **Feature.**
  - Grades are "based on how well their resumes match the qualifications specified in the job description."
  - No grade is given when there is no resume, the format is unsupported, there is no JD, or it is a campus requisition. C and D candidates "might still be a fit" ([Spotlight](https://doc.workday.com/hiredscore/en-us/workday-hiredscore/recruiter-productivity-/concept--spotlight.html?toc=3.6)).
- **Grade definitions** ([grades](https://doc.workday.com/hiredscore/en-us/workday-hiredscore/recruiter-productivity-/reference--candidate-grades.html)):
  - A: all basic qualifications and most preferred ones.
  - B: all basic qualifications.
  - C: "most but not all basic."
  - D: "does not meet most basic."
- **Aug 2026 change.** An LLM now "evaluates each screenable qualification individually against the candidate's parsed resume," and a Fit & Gap view explains the result. The rollout is opt-in ([release note](https://doc.workday.com/hiredscore/en-us/workday-hiredscore/hiredscore-release-notes/2026/august/wednesday%2D%2D5th-august.html.html)).
- **Bias analysis.** A third-party analysis found "no evidence of disparate impact" ([Workday](https://www.workday.com/en-us/legal/responsible-ai-and-bias-mitigation.html)).
- **Auto-reject.** "condition rules" can "automatically advance or decline candidates." Workday's own example declines candidates "ineligible to work in the country" ([Workday](https://doc.workday.com/admin-guide/en-us/human-capital-management/recruiting/candidates/prospect-and-candidate-management/uwd1485375819245.html)). Questionnaire points can "eliminate ineligible candidates" ([questionnaires](https://doc.workday.com/admin-guide/en-us/human-capital-management/recruiting/questionnaires/wjl1557399495805.html)).
- **Litigation (allegations, not findings).** In *Mobley v. Workday*, an age-discrimination collective was preliminarily certified on 16 May 2025 ([Order, Dkt. 128](https://www.akingump.com/a/web/j136HnNQbGP5id5rwiJBvE/aqeuu5/3_23-cv-770_128-order.pdf)). The order quotes a Workday filing describing "Candidate Skills Match," which reports "'strong,' 'good,' 'fair,' 'low,' 'pending,' and 'unable to score'." It also notes Workday's position that customers can "enable, disable, use, or ignore" its AI features.
- **Parsing.** Results "can vary with resume format and word order"; avoid "images or image-based styles" ([Workday](https://doc.workday.com/admin-guide/en-us/human-capital-management/recruiting/candidates/set-up-prospects-and-candidates/hdc1552497830785.html)). The profile upload accepts .pdf/.doc/.docx/.htm/.txt, with no image-based files ([Workday](https://doc.workday.com/admin-guide/en-us/human-capital-management/talent/professional-profiles/dan1370796362689.html)).

## SmartRecruiters (SAP)

- **SmartAssistant** ([whitepaper, Jan 2025](https://ta.smartrecruiters.com/rs/664-NIC-529/images/SmartRecruiters-AI-Whitepaper.pdf?version=1)):
  - It is a paid add-on that scores candidates "on a 5-star scale based on their skill overlap with the job ad."
  - Skills are extracted from the job's title, description and qualifications and from the CV's work history, education and text. They are normalized to ESCO, a taxonomy of about 14,000 skills.
  - The model is trained "to predict the likelihood of a candidate advancing … past the CV screening phase."
  - "AI-generated scores cannot be used as a criterion for automating … rejecting candidates."
- **Winston Match** ([SAP Learning](https://learning.sap.com/courses/smartrecruiters-for-sap-successfactors-academy-br/introducing-winston-match_f55ee6b8-e404-4ef4-87fa-056cab22f2ef_pt-BR)):
  - Scores are 1 to 4 stars, with the levels Very High, High, Medium and Low.
  - A hidden numeric score sets the sort order, and sub-scores cover skills, experience and education.
  - SAP warns that deciding solely on the AI score "pode ser problemático" ("can be problematic").
- **Knockouts.** Yes/no and dropdown questions "can be configured as knock-out questions," and candidates who pick a knock-out answer are rejected automatically ([SAP Learning](https://learning.sap.com/courses/smartrecruiters-for-sap-successfactors-academy/creating-rejection-screening-questions_ed2425b9-fd44-4e3d-ab8b-e96adca1c225)).

## iCIMS

- **Feature.**
  - iCIMS treats "Candidate Ranking using Role Fit" as an automated employment decision tool (AEDT) under NYC Local Law 144. Role Fit matches "candidate skills and experiences to those listed in a job description."
  - Audits ran in Nov 2022 and Nov 2023. The auditor and the figures are not public ([iCIMS](https://www.icims.com/blog/how-icims-supports-the-nyc-automated-employment-decision-tools-law/)).
  - The score shows "the experience match, skills match, and tier" ([iCIMS 2022](https://www.icims.com/?p=16993)).
- **Display and packaging *(snippet only)*.** Tiers are relative to each job's pool, and Talent Cloud AI is an add-on ([release notes](https://community.icims.com/articles/Knowledge/Release-Notes-Winter-Release-2021-iCIMS-Talent-Cloud-AI)).

## Gupy (Brazil)

- **Feature.**
  - The AI agents "organizam os currículos" ("organize the CVs") and do not "eliminar nenhum currículo" ("eliminate any CV"). "todas as decisões são tomadas diretamente pela Pessoa Recrutadora" ("all decisions are made directly by the recruiter").
  - Recruiters can adjust "pesos e prioridades" ("weights and priorities").
  - If a company picks another sort option, the AI ordering "não é aplicada" ("is not applied") ([privacy notice](https://gupy.io/politica-de-privacidade-candidatos)).
- **Inputs.**
  - The AI reads "somente os campos: habilidade e experiência" ("only the fields: skill and experience"), plus elimination-question answers and tests ([ordering](https://www.gupy.io/inteligencia-artificial/ordenacao-de-pessoas-candidatas-em-vagas)).
  - It also weighs company criteria such as seniority. Gupy contrasts this with old systems "que buscavam palavras-chave de maneira rígida" ("that searched for keywords rigidly").
  - Gupy suggests listing up to 30 skills and using your field's common terms, "não para manipular a ordenação" ("not to manipulate the ordering") ([blog, Oct 2026](https://www.gupy.io/blog-do-emprego/como-funciona-a-ordenacao-da-gupy)).
  - No number is documented, only an explanation of each candidate's position ([Gupy](https://www.gupy.io/nova-ordenacao-com-agentes-de-ia)).
- **Auto-reject.** "Critérios eliminatórios" ("elimination criteria") cause "reprovação imediata" ("immediate rejection"), and "os agentes de IA não atuam nessa etapa" ("the AI agents do not act at this stage") ([Gupy](https://www.gupy.io/inteligencia-artificial/criterios-eliminatorios-no-cadastro)).
- **Parsing.** A PDF/doc/docx upload only *autofills* the profile, and the result "não chega a ser 100%" ("is not quite 100%"). Gupy advises 1 column, no images, and checking every field. The company "não terá acesso ao documento" ("will not have access to the document"); the filled-in fields are what gets ranked ([autofill](https://www.gupy.io/inteligencia-artificial/preenchimento-do-curriculo)).

## The "75% rejected" claim

- **Origin.** Fortune (2014) says the claim "probably came from a study by a job search services firm called Preptel" ([Fortune](https://fortune.com/2014/08/22/how-to-keep-your-resume-from-getting-lost-in-cyberspace/)). The study itself was not found: **unverified**.
- **Closest primary evidence.** In the HBS/Accenture *Hidden Workers* report (2021), more than 90% of employers use their systems "to initially filter or rank" candidates. "88% of employers agree … qualified high-skills candidates are vetted out … because they do not match the exact criteria" (94% for middle-skills workers) ([HBS](https://pubwww.hbs.edu/managing-the-future-of-work/Documents/research/Hidden%20Workers%20Executive%20Summary.pdf)).
- **Verdict.** This supports "rigid criteria and filters screen out qualified people." It does not support "75% are auto-rejected by robots."

## Implications for an ATS match % estimate

1. **Knockout gate (pass / fail / unknown), never averaged into the score.**
   - Covers work authorization, country or timezone, language, licences or certifications, on-site or relocation, and minimum years.
   - Answers come only from `profile/application_answers.yaml`. Anything else is "unknown — ask the candidate."
   - On a fail, say "likely auto-rejected *if* the employer configured this question."
2. **Requirement coverage % (the headline).**
   - Split JD requirements into must-haves (required or basic) and nice-to-haves (preferred).
   - Rate each one met / partial / not met / unknown, using only evidence from `master_profile.yaml`, including `verified_equivalents`.
   - Score = (2 × must met + 1 × nice met + half points for partial) / maximum × 100. This is Workable's formula and close to Ashby's criteria-met percentage.
   - Show unknowns separately; they mirror Workable "Unknown", Ashby "uncertain" and Greenhouse "Needs manual review".
3. **Skills normalization.** Map synonyms to one skill and count each requirement once, as Greenhouse (related terms), SmartRecruiters (ESCO) and the semantic matchers do. Repeating a keyword must not raise the score.
4. **Tier (HiredScore logic).** Show it next to the percentage, because real ATSs mostly show tiers.
   - A = all must-haves and most nice-to-haves.
   - B = all must-haves.
   - C = most must-haves.
   - D = fewer than that.
5. **Title and seniority alignment (aligned / stretch / mismatch).** Use CV titles verbatim, as Greenhouse (titles and years), Gupy (seniority) and HiredScore (parsed experience) do.
6. **Parsing health, kept outside the percentage.** Check for extractable text, a single column, no tables or text boxes, contact details outside headers and footers, no graphics, spelled-out titles, and .docx or .pdf under 2.5 MB. Frame failures as "risk of not being scored," not "risk of rejection." On Gupy and Workday, remind the user to review the autofilled fields.

**The tool must NOT claim:**
- that the number is the employer's score, or that the employer uses AI matching at all;
- precision finer than about ±10 points, given hidden recruiter weights, relative pools (iCIMS) and outcome-trained models (SmartRecruiters);
- that a low score means auto-rejection;
- that keywords "beat the ATS," or that 75% of CVs are rejected by bots;
- any credit for skills that are not in `master_profile.yaml`.

**Legitimate levers to surface:**
- cover each must-have truthfully, in the field's standard terms;
- answer knockout questions accurately;
- keep the CV parseable;
- on Gupy, fill *Experiência* and *Habilidades*;
- on Workable, form answers count, but on Greenhouse they don't feed Talent Matching.

## Open questions / could not verify

- **Lever:** whether recruiters see a percentage or a label; the per-job, English-only and region limits; parsing formats; the knockout workflow (help center *snippet only*).
- **iCIMS:** the tier mechanics, add-on status, audit figures, knockouts and parsing (login-walled).
- **SmartRecruiters:** Winston Match packaging; the July 2025 auto-rejection rules (page blocked); resume formats.
- **Ashby:** resume formats and parser; LLM provider; whether the percentage column is on by default.
- **Workday:** autofill file types; parser vendor; whether HiredScore is a separate SKU; impact ratios (published only as an image); the *Mobley* merits are undecided.
- **Workable:** the names of the 7 free-plan categories.
- **Gupy:** the ranking model or vendor; whether recruiters see a numeric fit value.
- **Greenhouse:** Warden dashboard figures not reviewed.
- **The 75% claim:** the original Preptel document was not found.
