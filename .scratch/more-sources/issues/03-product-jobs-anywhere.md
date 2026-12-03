# 03: Product Jobs Anywhere

**What to build:** a source that reads the server-rendered pages
`https://productjobsanywhere.com/jobs/product-managers/latam/` and `/worldwide/` once per Run.
- Each listing becomes a Job, with the employer's ATS link as its apply URL.
- Keep the `utm_source=ProductJobsAnywhere` tag as attribution.
- Where the ATS is a known company board (Greenhouse, Lever, Ashby…), reuse the existing ATS handling to fetch the
  full description.
- Add it to Preferences, on by default.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Parsed from a recorded HTML fixture; titles, companies, locations and ATS links come through
- [ ] The full description comes from the ATS when the link is a supported board
- [ ] Duplicates with company boards are merged by the existing dedupe
