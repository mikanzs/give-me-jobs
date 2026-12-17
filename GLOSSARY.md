# give-me-jobs

A personal job-search agent: it finds remote roles a candidate can actually be hired for, prepares honest
application materials from the candidate's own record, applies within guardrails, and tracks what happens next.

## People

**Candidate**:
The person, living in Latin America, the agent searches and applies for; the one who owns the data and makes every
sensitive decision. Not necessarily technical, and not necessarily in a tech profession.
_Avoid_: user (when the job seeker is meant), applicant

## The candidate's own information

**Fact bank**:
The verified record of the candidate's experience, drawn from their CV (by an import the candidate reviews on the
board's Your CV page, keeping only what the CV says word for word); the only source generated material may claim.
_Avoid_: profile (alone), master data

**Application answers**:
Answers the candidate has given for recurring form questions (eligibility, compensation, availability, consents).
An unanswered one is unknown, never guessed.
_Avoid_: defaults, form data

**Sensitive** (answer or question):
One only the candidate decides: work authorization, visa sponsorship, nationality, relocation, contract type,
compensation, consents and legal attestations, demographics, criminal history. The agent never answers it on its own
and never pre-fills or suggests a value; it is marked wherever the candidate is asked.

**Preferences**:
How the candidate wants the agent to search, apply, schedule and display things.
_Avoid_: settings (when the candidate's choices are meant), config

## Finding and judging jobs

**Job**:
A single posting the agent is tracking, from discovery until it is closed.
_Avoid_: opportunity, vacancy, position, lead

**Lead**:
A job hint taken from the candidate's job-alert emails that has not yet been turned into a Job.
_Avoid_: alert

**Eligibility**:
Whether someone living where the candidate lives can actually be hired for a Job, with the posting's own words as evidence.
_Avoid_: remote-friendly

**Location tag**:
A short label on a Job saying where the employer hires, read by rules from the posting's location, workplace and
description, each with the posting's own words behind it, and shown only when the posting says so:
- **National**: a Brazil-based role (a Brazilian location, a Brazilian entity, or a CLT/PJ contract);
- **International**: an employer abroad hiring remotely (from LATAM, anywhere or the US, or through an employer of
  record). At most one of National and International;
- **Remote: Brazil**, **Remote: LATAM**, **Remote: US**, **Remote: anywhere**: the employer hires remotely from there.
  A Job can carry several. Remote: US shows only on Jobs that pass Eligibility: Jobs open only to the US stay
  filtered out.
_Avoid_: remote-friendly, region, location badge

**Fit score**:
A 0-100 judgement of whether a Job is right for the candidate, given their record and Preferences.
_Avoid_: match, rating

**Rules-based scoring**:
Scoring done without AI, from the keyword taxonomy and fixed rules only.
_Avoid_: heuristic

**ATS match**:
A 0-100 estimate of how well one specific CV would read to the employer's applicant tracking system for one Job.
Never blended with the Fit score.
_Avoid_: CV score, keyword score, fit

**Must-have** / **Nice-to-have**:
A requirement the posting states as mandatory, versus one it states as preferred.
_Avoid_: hard / soft skill (that is a different distinction)

**Knockout question**:
A form question whose answer an employer can set to reject an applicant automatically
(work authorization, location, licences, minimum years).
_Avoid_: screening question (too broad)

**ATS model**:
What is known, from the vendor's own documentation, about how one applicant tracking system reads, filters and ranks
candidates. Used to shape the ATS match when a Job's system is known.
_Avoid_: ATS profile (collides with the candidate's profile), ATS rules

**Run**:
One pass of the agent's routine: search, evaluate, prepare, apply, monitor, report.
Only one Run is in progress at a time. A Run is in progress, finished, failed (it stopped on an error), or
interrupted (its program was cut off before it could end).
The **latest search** is the set of Jobs first found in the most recent Run.
_Avoid_: cycle, job (for a Run)

**Qualified**:
A Job that is eligible and scores at or above the apply threshold.

**Review queue**:
Jobs that are promising but need the candidate's judgement first (borderline score or unclear eligibility), or a Job
the candidate held back from Qualified or rescued from Low fit. A Job the candidate put there stays when its scores
are worked out again, and the agent never applies to it.

**Ready**:
A Job whose application materials are prepared, and approved by the candidate where a Cover letter is involved,
waiting to be applied to.
_Avoid_: prepared (in candidate-facing text)

**Blocked**:
A Job that cannot move until the candidate answers a Pending question or reviews something.

**Manual**:
A Job the candidate applies to personally on the employer's site: its site requires the candidate's own account, or
the candidate chose to apply themselves.

**Pending question**:
A form question the agent refused to answer on its own and queued for the candidate.

## Application materials

**Tailored CV**:
A job-specific version of the candidate's CV that only reorders, selects and rewords facts from the Fact bank.

**Cover letter**:
A letter written for one Job, produced only when the form requires one or the fit makes it worth it.
It is a **draft** until the candidate approves it; only an approved letter is ever sent.

## After applying

**Application**:
The record of one submission attempt for a Job; a Job has at most one.
_Avoid_: applied job

**Submitted**:
An Application whose submission was confirmed by something observed (confirmation page, application id, or email).
This is what "succeeded" means.
_Avoid_: applied, sent, succeeded

**Unconfirmed**:
An Application that was sent but whose confirmation was never observed.
_Avoid_: pending, probably submitted

**Response**:
Any reply from the employer after submission: review, assessment, interview, rejection or offer.
_Avoid_: feedback

**Offer**:
An employment offer received for an Application.

**Closed**:
A Job that has ended:
- rejected, or withdrawn by the candidate;
- an Offer the candidate accepted or declined;
- dismissed by the candidate as **not interested** (never applied to);
- **expired**: not applied to, and its posting grew older than the candidate's limit (Preferences, 30 days by
  default), so a Run closed it;
- or the posting was taken down.

A Job the candidate dismissed, or one that expired, can be put back where it was. One whose posting was taken down
stays Closed.

## Operating modes

**Apply mode**:
How far the agent may go when applying: **dry run** (fill and capture, never submit), **assisted** (the candidate
confirms each submit) or **auto** (submits when every guard passes).

## The board

**Job board**:
The page, served on the candidate's own computer only, that lists every Job as a row under its stage, before or after submitting, with a stage list that filters.
_Avoid_: dashboard, UI

**Needs you**:
The board's stage of Jobs waiting on the candidate, listed first and named in the yellow band: Blocked, Manual, or with a draft Cover letter to approve, each
saying what it needs.

**In process**:
The board's stage of Applications with a Response that is neither an Offer nor a rejection: in review, assessment,
interview, or information requested.

**Finish setup checklist**:
The board's list of what the candidate still has to set up: their Fact bank, Application answers, an AI option, the
browser the agent applies with, the schedule and, optionally, the email monitor, each with how to fix it. It uses the
same checks as `gmj doctor` and goes away once every required item is done.
_Avoid_: onboarding (that is making the Fact bank), wizard
