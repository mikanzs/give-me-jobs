# Job sources: which sites the agent can read (researched 2026-12-03)

This note answers `.scratch/more-sources/issues/01-research-sources.md`.

**How it was checked (2026-12-03):**
- Each site was fetched without logging in.
- Each public feed or API was fetched once.
- "Unverified" means the point could not be confirmed.

Re-check before relying on prices or terms: sites change them often.

## Summary

| Site | Operating | Publishes | Access | Login/pay | Terms on automation | LATAM coverage | Verdict |
|---|---|---|---|---|---|---|---|
| Apply Chill (applychill.com) | Yes | Aggregated postings (~990k) | Server-rendered collection pages with JSON-LD; no public API | None to browse | "no scraping beyond our documented API", but no API is documented | Strong (9,358 remote-Brazil; 21,879 remote-LATAM) | **Add once Apply Chill agrees**; until then manual |
| Jobspresso | Yes | Curated remote postings | WP Job Manager RSS; WP REST; `/jobs/feed/` | None | robots `Disallow: /*?`; terms: personal, non-commercial viewing | Low (Product roles mostly US/CA/EU) | **Add** (RSS, personal use) |
| We Work Remotely | Yes | Postings | Product RSS works free (130 items) | Applying to non-Boosted jobs needs WWR Pro | "Anyone can use the feed… attribute the links back" | Medium ("Anywhere in the World" often) | Feed free; applying paid. **The Candidate decides** |
| Remote OK | Yes | Postings | `/api` JSON works | None | Followed link back and "Remote OK" named as source | Low | **Keep** |
| Welcome to the Jungle | Yes | Postings (EU/US) | No feed; blocks scripts (403) | None to browse | No clause found | Unverified, likely low | Alerts / manual |
| Built In | Yes | Postings (US) | No feed | None to browse | Bans bots and scrapers | Low | Alerts / manual |
| Hired | **No** (now LHH) | — | — | — | — | — | Leave out |
| FlexJobs | Yes | Paywalled postings | Refuses scripts | Paid | Unverified | Unverified | Leave out |
| Indeed | Yes | Postings | 403 to scripts; RSS disallowed | None to browse | Bans bots, scrapers, "AI or Agentic AI" | Yes (br.indeed.com) | Alerts / manual |
| Just Remote | Yes | Postings (some paywalled) | Server-rendered JSON | Power Search paid | No clause found | No Product category | Leave out |
| Working Nomads | Yes | Curated postings | Free JSON `/api/exposed_jobs/` | Premium for full set | No clause; API linked in footer | Some | Add, low priority |
| Dynamite Jobs | Yes | Remote postings | Client-rendered; `/api/` disallowed | Free account | No clause found | Unverified | Alerts |
| AngelList Talent → Wellfound | Yes (renamed 2022) | Startup postings | Server-rendered role pages; no feed | Login to apply | No clause found | Low (US-heavy) | Alerts / manual |
| Landing.jobs | Yes | Tech postings (PT/EU) | `/api/v1/jobs` exists but robots-disallowed | None | No clause found | Low | Leave out |
| EU-Startups Jobs | Yes (small) | EU startup postings | Server-rendered; empty feed | None | robots allows all | Low | Leave out (or manual) |
| Y Combinator Jobs | Yes | YC startup postings | Server-rendered | YC account to apply | **Bans scraping** | Low (mostly Remote US) | Alerts / manual |
| Work at a Startup | Yes | YC startup postings | Server-rendered | YC account to apply | YC terms ban scraping | Low | Manual |
| Startup Jobs (startup.jobs) | Yes | Startup postings | Cloudflare challenge on every page | Bot wall | Blocked | Unverified | Leave out |
| Contra | Yes | Freelance gigs | `/jobs` needs login | Login | Bans bots | Unverified | Leave out |
| Toptal | Yes | Vetted-talent network | No postings | Screening | Bans scrapers | n/a | Leave out (apply manually to the network) |
| Upwork | Yes | Freelance gigs | RSS ended Aug 2024; OAuth API | Login | robots disallows job RSS and search | Freelance | Leave out |
| Fiverr Pro | Yes | Freelance services | Bot check | CAPTCHA | `Disallow: /pro/*` | n/a | Leave out |
| Braintrust | Yes | Freelance/contract marketplace | Server-rendered | Sign-up to apply | Unverified | Low (US-only) | Leave out (or manual) |
| Wellfound "stealth startups" | Yes | Listings under placeholder names | Part of Wellfound | Login to apply | As Wellfound | Unverified | Manual (via Wellfound) |
| Product Jobs Anywhere | Yes | Remote product-team postings | Server-rendered region pages with direct ATS links | None | robots `Allow: /`; no terms page | **Strong** (LATAM page: 24 PM jobs) | **Add** |
| GrowthRoles | Yes | Marketing and sales jobs only | Server-rendered | Free | "Automated use… welcome" | n/a | Leave out (no Product roles) |
| Techstars Jobs | Yes | Portfolio postings (Getro) | Server-rendered `__NEXT_DATA__` | None | robots `Allow: /`, `Crawl-delay: 1`; **terms ban bots** (found 2026-12-03) | Low | On hold: the Candidate decides |
| VentureLoop | Yes (rebuilt) | VC-backed postings | Details need registration | $19/mo for full set | **Bans scraping** and bypassing membership | Unverified | Leave out |

## Per site

### Apply Chill (https://applychill.com)
- **What it is:** a free job search engine for tech and remote jobs (~992,648 open jobs).
- **Collection pages** are server-rendered: 24 per page, with schema.org `ItemList` JSON-LD:
  - `/collections/remote-product` (4,240);
  - `/collections/remote-latam` (21,879);
  - `/collections/remote-brasil` (9,358, "open to candidates in Brazil").
- **Job pages** carry `JobPosting` JSON-LD with `datePosted` and `applicantLocationRequirements`.
- **No public API found:** `/api/jobs` and `/api/docs` return 404.
- **robots.txt:** `Allow: /` for `*`. AI crawlers are allowed only on `/`, `/pricing`, `/about` and `/collections/`, with
  `Disallow: /collections/*?`.
- **Terms** (https://applychill.com/terms): "no scraping beyond our documented API, no attempting to bypass rate limits
  or authentication."
- **Verdict:** the best content for Brazil and LATAM, but adding it needs Apply Chill's written OK or API access first.
  Until then: browse `/collections/remote-brasil` and use `gmj add <url>`.

### Jobspresso (https://jobspresso.co)
- **Platform:** WordPress with WP Job Manager. Its taxonomy names are swapped: role categories live in `job-types`,
  where Product is id 98, slug `product-mgmt`.
- **Feeds:**
  - RSS, filtered to Product: `https://jobspresso.co/?feed=job_feed&job_types=product-mgmt`;
  - REST: `https://jobspresso.co/wp-json/wp/v2/job-listings?job-types=98`. Its meta holds `_job_location`,
    `_application` (the employer's apply URL), `_remote_position` and `_filled`;
  - robots-clean: `https://jobspresso.co/jobs/feed/` (20 latest, all categories).
- **robots.txt:** `Disallow: /*?`, so the filtered URLs are technically disallowed. `/jobs/feed/` is clean.
- **Terms:** "personal, non-commercial transitory viewing only"; no mirroring.
- **Polling:** the feed asks for hourly updates at most.
- **LATAM coverage:** the latest 20 Product listings were US, Canada, UK or Europe.
- **Verdict:** add for personal use. Read `/jobs/feed/` and filter locally, or read the Product feed. Poll at most once
  per Run.

### We Work Remotely (https://weworkremotely.com)
- **Plans** (FAQ, https://weworkremotely.com/frequently-asked-questions#job_seekers):
  - Basic (free): browse and save;
  - WWR Pro ($14.95/month, 12-month commitment): unlimited applications;
  - "Boosted" jobs: anyone can apply.
- **The Product RSS** (`/categories/remote-product-jobs.rss`) works without payment: 130 items, full descriptions.
- **Catch:** the "To apply" link points back to WWR, whose apply button is locked, so the employer's own apply URL is
  not in the feed. To apply, the Candidate would have to find the role on the company's own careers site.
- **Feed terms** (https://weworkremotely.com/remote-job-rss-feed): "Anyone can use the feed, all we ask is that you
  attribute the links back."
- **Verdict:** the feed still works for finding Jobs, but applying through WWR needs Pro. Keeping or removing it is
  the Candidate's choice.

### Remote OK (https://remoteok.com/api)
- **Works:** JSON with 100 latest jobs.
- **The API's own terms:** link back with a followed link, and name Remote OK as the source.
- **robots.txt:** `ai-train=no`, `use=reference`.
- **LATAM coverage:** 58 of 100 jobs are US-only; the 3 PM roles were US or Canada only.
- **Verdict:** keep, with attribution.

### Welcome to the Jungle, Built In, Indeed, Dynamite Jobs, Wellfound, Y Combinator Jobs, Work at a Startup
- **None offers a usable public feed**, or their terms forbid automated reading:
  - Built In: bans "bots, spiders, scrapers";
  - Indeed: bans "bots, scrapers, spiders, AI or Agentic AI" without written permission, disallows its RSS, and
    answers scripts with 403;
  - Y Combinator: bans "data mining, robots, scraping";
  - Welcome to the Jungle: answers scripts with 403.
- **Wellfound** is the former AngelList Talent (renamed November 2022). Stealth startups are ordinary Wellfound
  listings under placeholder company names; there is no separate feed.
- **Verdict:** use each site's own email alerts, then `gmj add <url>` for the postings worth tracking.

### Working Nomads (https://www.workingnomads.com)
- **Free JSON API**, linked in the site footer: `/api/exposed_jobs/`. It held 38 recent jobs, none of them Product.
- **Some locations name LATAM** ("Europe, Latin America, Canada").
- **robots.txt** disallows nothing, and no scraping clause was found.
- **Terms** (`/terms-and-conditions`, checked 2026-12-03): no scraping clause; they forbid reselling or
  commercially exploiting the Service and building a competing product. The API has no Product category: PM roles sit
  under Management, so titles decide.
- **Verdict:** add, low priority.

### Product Jobs Anywhere (https://productjobsanywhere.com)
- **What it is:** "No hybrid roles, no US-only teams."
- **Region pages:**
  - `/jobs/product-managers/latam/` (24 PM jobs);
  - `/jobs/product-managers/worldwide/` (15).
- **Each job links straight to the employer's ATS** (Ashby, Pinpoint, Rippling…), tagged
  `utm_source=ProductJobsAnywhere`.
- **robots.txt:** `Allow: /`. No terms page was found.
- **Verdict:** add. It is the highest-value new source for LATAM. Read both pages once per Run and keep the
  `utm_source` tag as attribution.

### Techstars Jobs (https://jobs.techstars.com)
- **Platform:** a Getro board. `?q=product manager` is server-rendered, with jobs in `__NEXT_DATA__`.
- **robots.txt:** `Allow: /`, `Crawl-delay: 1`. Getro's own API host disallows everything, so it must not be used.
- **LATAM coverage:** the first page of PM results was all on-site and outside LATAM.
- **Verdict:** add, low priority. Filter remote and LATAM locally, and keep 1 s between requests.
- **Terms (found while building ticket 04, 2026-12-03):** the board's footer links to Techstars' Terms of Use
  (https://www.techstars.com/terms-of-use), which cover "each website that links to these Terms" and forbid using "any
  bot, spider, indexing agent, AI tool [...] or other manual or automatic device to retrieve, index, 'scrape' [...] any
  Content". That fails the spec's rule of terms that allow automated reading, so the source was not built. Until the
  Candidate decides: browse the board and use `gmj add <url>`.
- **Also seen:** `?q=product manager` lists 20 roles per page, almost all on-site; adding
  `filter=eyJ3b3JrX21vZGUiOlsicmVtb3RlIl19` (base64 of `{"work_mode":["remote"]}`) lists remote ones only (42 then).
  `page=` is ignored, so further pages need the Getro API, which robots disallows.

### Left out, and why
- **Shut down:** Hired. It redirects to LHH; its own notice says it was folded into LHH on 14 June 2024.
- **Paid:**
  - FlexJobs: subscription, and it refuses scripts;
  - VentureLoop: $19/month for the full set, and its terms ban scraping and bypassing membership.
- **Bot walls:**
  - startup.jobs: a Cloudflare challenge on every page;
  - Fiverr Pro: a "human touch" check.
- **Freelance or vetted networks, not Job postings:**
  - Upwork: RSS ended August 2024, and the API needs OAuth;
  - Contra: login, and its terms ban bots;
  - Toptal: screening process, and its terms ban scrapers;
  - Braintrust: freelance and mostly US-only.
- **Off target:**
  - GrowthRoles: marketing and sales only;
  - Just Remote: no Product category, and its hidden jobs are paywalled;
  - Landing.jobs: Europe, with its API robots-disallowed;
  - EU-Startups Jobs: about 26 jobs, EU only.
