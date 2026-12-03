# Spec: More job sources

Status: ready-for-agent
Order: after Card at a glance

## Request (the Candidate, 2026-12-03)

- **Add:** Apply Chill and Jobspresso (jobspresso.co).
- **Remove:** We Work Remotely, because it now asks for a paid subscription.
- **Check whether each of these is or can be a source:**
  - Welcome to the Jungle, Remote OK, Built In, Hired, FlexJobs, Indeed, Just Remote, Working Nomads, Dynamite Jobs;
  - AngelList Talent, Landing.jobs, EU-Startups Jobs, Y Combinator Jobs, Startup Jobs, Contra, Toptal, Upwork,
    Fiverr Pro, Braintrust;
  - Wellfound (stealth startups), Product Jobs Anywhere, GrowthRoles, Techstars Jobs, VentureLoop, Work at a Startup.

## Status on 2026-12-03

- **Sources today:**
  - company boards (Greenhouse, Lever, Ashby, Workable, SmartRecruiters);
  - Remotive, Remote OK, Himalayas, Jobicy, Get on Board, We Work Remotely (RSS);
  - LinkedIn job-alert emails.
- Of the list above, only Remote OK is included.

## Rules every source must meet

- These come from CLAUDE.md and the existing sources:
  - a public API, feed or page that is readable without a login, payment or CAPTCHA;
  - terms that allow automated reading;
  - attribution where the terms ask for it;
  - a few calls per Run.
- A site that fails these is either:
  - left out, with the reason recorded; or
  - handled the way LinkedIn is: alert emails, or manual `gmj add`.
- Freelance marketplaces (Upwork, Fiverr Pro, Toptal, Contra, Braintrust) post gigs or vet talent rather than publish
  Jobs. The research decides whether any of them fits the Job model at all.

## Tickets

- 01: Research the sources (below).
- Implementation tickets are written from 01's findings: one per source, or per family of sources.

## Decisions (2026-12-03)

- **We Work Remotely:** removed, because applying through it needs a paid plan.
- **Apply Chill:** manual only. Its terms forbid automated reading, and the Candidate chose not to ask for access.
- **Build order:** one ticket at a time, after Card at a glance, in the order 02 → 03 → 04 → 05.
