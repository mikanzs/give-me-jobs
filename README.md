# give-me-jobs

A local, guard-railed job-search agent for **remote Product Manager / Senior PM / Product Builder roles open to people living in Brazil**.
Runs on Windows, macOS, Linux or Docker. Your data stays on your machine and out of git (see [Your data](#your-data-and-the-example-candidate)).

| Need | What it does | Command |
|---|---|---|
| 1. Is my CV good enough? | Checks 3 things separately: parsing (layout), the ATS match (an estimate, ±10), qualifications. From that same ATS match it decides to **use your CV as it is, lightly optimise it, write a custom CV or ask for your review**, builds a tailored DOCX only when it helps, and shows the match before → after | `gmj cv check [job]` · `gmj cv tailor <job>` |
| 2. Daily international jobs | Greenhouse/Lever/Ashby/Workable/SmartRecruiters boards + Remotive, RemoteOK, Himalayas, Jobicy (LATAM), Get on Board, Jobspresso, Product Jobs Anywhere, and Working Nomads (off by default: few LATAM jobs). Filters by title, freshness and **real Brazil/LATAM eligibility**, then scores 0-100 with your weights | `gmj discover` |
| 3. Cover letters | Only when the form requires one, fit ≥ 85, or there's a strong product link. Follows your cover-letter template. Each letter is a **draft until you approve it** (in the Job's detail on the board, or the terminal): only an approved letter is ever sent; a dry run may preview a draft | automatic · `gmj cover-letter show\|approve\|rewrite\|drop <job>` |
| 4. Apply | Fills the form in a real browser; stops on CAPTCHAs, logins and unknown/sensitive questions; "submitted" only with a confirmation | `gmj apply <job> --mode dry_run\|assisted\|auto` |
| 5. Monitor | Read-only email (confirmations, rejections, interviews, assessments), closed postings, follow-up dates, XLSX tracker | `gmj monitor` · `gmj export` |
| 6. Interviews | Prep pack (requirements, honest gaps, STAR story map, likely questions), interactive mock interviews with rubric feedback, take-home/presentation scaffolds | `gmj interview prep\|mock\|case <job>` |

`gmj run-daily` chains everything; `gmj schedule install` runs it on weekdays at 09:00 (Brazil time) plus a Monday weekly review.
`gmj ui` opens the Job board in your browser, laid out like a departures list: every Job is a row with its scores, its
route of stages (Found, Qualified, Ready, Sent, then an outcome), what it needs from you and how long ago things
happened. A yellow band on top names the next Job that Needs you, and the list of stages, before and after submitting,
filters the rows. Drag a row onto a stage, or use Move to on an opened row, to record what happened. While you drag,
the stages the row can't go to are dimmed, and Move to lists only the stages it can go to. You can:
- hold a Qualified Job in Review, so the agent doesn't apply yet;
- rescue a Low fit Job into Review;
- take any Job you haven't applied to as yours to apply on the employer's site (Needs you); a Job already waiting
  in Needs you (Blocked, or its Cover letter a draft) has an **I'll apply myself** button for that;
- close it as not interested;
- record a Response, an Offer, or how it ended, including an Offer accepted or declined.

A stage you chose stays when the scores are worked out again. The result shows in a notice in the corner, whose
**Undo** puts the Job back where it was: for a Job you moved, Undo is the only way back. A Job you closed (or that
expired) can also be moved back from Closed later.
Each Run closes a Job you haven't applied to once its posting is older than your limit, as Expired (Preferences:
"Close Jobs not applied to after", 30 days by default); the header says how many, and you can move one back.
It runs on your computer only (http://127.0.0.1:5627/, or the next free port), loads nothing from the internet, and
opens the board already running instead of starting another.
Its **Run now** button starts the same Run as `gmj run-daily`, in your Apply mode (Assisted and Auto ask first); the
header says how the latest Run is going or how it ended. Only one Run runs at a time, whoever started it: a second
one is refused, and a Run whose program was cut off (killed, the computer turned off) shows as interrupted.
Its Latest search tab ranks the Jobs the most recent Run found first by Fit score, with the filtered-out ones and why
at the bottom; pick an earlier Run to compare, and open any row to see its detail.
Its Preferences page edits how the agent searches, applies and schedules, the AI option and the Fit weights, saving
only to `config/settings.local.yaml` (a schedule change re-installs the scheduled tasks); secrets show only as set or
missing. Hidden stages and the sort order are remembered in your browser. Your Application answers are edited there
too and saved only to your own `profile/application_answers.yaml`: an empty one stays unknown, and sensitive ones (work
authorization, sponsorship, nationality, relocation, contract type, compensation, consents) are marked and never
suggested.
Until setup is finished, a Finish setup checklist at the top of the board shows what is left (your Fact bank,
Application answers, the AI option, the browser, the schedule, and optionally the email monitor), each with how to fix
it. It runs the same checks as `gmj doctor`, whose last line lists the same items, and goes away once every required
one is done. Of the Application answers, only those most forms ask (where you live, your current company and title)
are required; the others, and every sensitive one, are listed but may stay unknown: a form that asks one waits for
you. Opening the board never asks your AI option anything or starts the browser: **Check again** does, once, and the
board keeps what it found until it stops.
The board's **Your CV** page makes your Fact bank from your CV: upload a PDF or Word (.docx) file of 2.5 MB or less,
and your AI option reads it in the background into a draft. A rules check keeps only what your CV says word for word
(titles exactly as written; anything else is listed as left out), and you look the draft over before anything is
used: **Use this** makes the CV your master CV, the draft your Fact bank, and sets the Application answers your CV
states (where you live, your current company and title, language levels; never a sensitive one); **Discard** changes
nothing. Only your latest CV is kept, and uploading another first asks before it overwrites them. An answer you edit
afterwards stays until your next import. The page also shows the CV in use and how applicant tracking systems read it.
On Windows, setup also puts a **give-me-jobs** shortcut on your Desktop that opens the board with no terminal.
When you change your Fact bank, Application answers or Preferences, the next Run works out again the scores of the Jobs
with no Application yet (`gmj rescore` does it now; `gmj show <job>` says when a score is out of date). After an update
to the Eligibility rules, `gmj recheck-eligibility` checks the Jobs already found again (no AI call) and says what
changed.

## Quick start
```bash
./setup.sh                                  # Windows: powershell -ExecutionPolicy Bypass -File setup.ps1
# sign in to Claude Code once (`claude`): it is the default AI, then:
uv run gmj doctor                           # what can run on this machine
uv run gmj sources check                    # verify the company board tokens in config/companies.yaml
uv run gmj run-daily                        # first Run (apply.mode starts as dry_run)
```
Setup is the same on Windows, macOS and Linux, and safe to re-run at any time (to repair or update an install):
1. Installs [uv](https://docs.astral.sh/uv/) with its official standalone installer, only if it is missing.
2. `uv sync --locked --inexact`: uv picks or downloads a Python the project supports (see `requires-python` in
   `pyproject.toml`), whatever Python your system has, into `.venv/`, and installs the exact versions in `uv.lock`.
   The contributors' extras (pytest) are not installed, but are kept if you added them.
3. Installs the Chromium browser that Playwright drives (on Linux you may also need `uv run playwright install-deps`).
4. Creates the local files that are missing, and never overwrites one that exists: `.env` from `.env.example`, and,
   in `profile/`, empty Application answers and the cover-letter template. It never creates a Fact bank (see below).
5. Turns on the commit guard (`git config core.hooksPath .githooks`) and checks that this repository has its own
   commit identity. Setup never sets one, since it is personal: when there is none, it shows how to set a GitHub
   no-reply address for this repository only (`git config --local user.email "<id>+<username>@users.noreply.github.com"`),
   so your real email never reaches the history, and carries on.
6. Installs the schedule (`gmj schedule install`): weekday Runs at 09:00 and the Monday 08:30 weekly review,
   Brasília time (`schedule.*` in Preferences), converted to this machine's clock. Windows Task Scheduler gets two
   tasks, macOS/Linux two cron lines; re-running replaces them. Scheduled Runs use your apply mode, which starts as
   **dry_run**; since nobody is at the screen, **assisted** works as dry run there (forms filled, nothing
   submitted), while **auto** is kept once you choose it. On Windows the tasks start `data/run-daily.cmd` and
   `data/run-weekly.cmd`; on every system the scheduled command runs Python in UTF-8 mode, puts the Claude Code
   found at install time on PATH (installed it later? run setup again) and logs to `data/logs/run-daily.log` and
   `data/logs/run-weekly.log`. The schedule always runs the folder it was installed from: in a second checkout or a
   git worktree, skip this step with `GMJ_SKIP_SCHEDULE=1`.
7. Windows only: puts a **give-me-jobs** shortcut on your Desktop (the one Windows shows, OneDrive's included). It
   runs `gmj ui` with no console window, so it opens the board, or the one already running; re-running setup
   replaces it. Like the schedule, it opens the folder setup ran in: in a second checkout or a git worktree, skip
   this step with `GMJ_SKIP_SHORTCUT=1` (`GMJ_DESKTOP` puts it in another folder).
8. Runs `gmj init`: it creates the tracker, writes the baseline ATS check of your CV once you have a Fact bank, and
   ends with `gmj doctor`, which also shows whether the schedule is installed for this folder and when the next Run is.

Prefix commands with `uv run`, or activate the environment once per terminal (`source .venv/bin/activate`; Windows:
`.\.venv\Scripts\Activate.ps1`) and type `gmj …` directly. Contributors: run `uv sync --extra dev` once to get the
test tools. After changing dependencies in `pyproject.toml`, run `uv lock` and commit `uv.lock`.
Docker (always-on, headless): `docker compose up -d`.

## Before you let it apply
1. Answer `profile/OPEN_QUESTIONS.md` (work eligibility, salary range, location, notice period, consent). Until then, forms that need them are **queued**, not guessed: `gmj pending` → `gmj answer <id> "…" --remember`.
2. Roll out in three steps in `config/settings.local.yaml → apply.mode` (your Preferences, see below):
   **dry_run** (fills + screenshots in `data/screenshots/`, never submits) → **assisted** (visible browser, you confirm each submit) → **auto** (submits when every guard passes, max `apply.max_per_day`).

## Your data and the example candidate
Nothing personal or secret is ever committed ([ADR-0001](docs/adr/0001-personal-data-never-in-version-control.md)).
These locations live only on your machine and are git-ignored:

| Location | What it holds |
|---|---|
| `profile/` | your CV, Fact bank (`master_profile.yaml`), Application answers, stories, cover-letter template, open questions |
| `config/settings.local.yaml` | your Preferences: any key from `config/settings.yaml`, deep-merged on top of the shared defaults (e.g. `apply: {mode: assisted}`) |
| `CLAUDE.local.md` | your personal rules for Claude Code (e.g. how your job titles must be written) |
| `.env` | secrets: AI keys, email password (template: `.env.example`) |
| `data/` | tracker, generated CVs and letters, reports, screenshots |

`profile.example/` is a fictional candidate (Marina Costa Ventura) with the same files, so you can see the expected
shape; the tests run on it. It is never used as your Fact bank: without your own `profile/master_profile.yaml`,
`gmj doctor` reports **onboarding needed** and preparing or applying refuses, so a made-up person's facts never reach
an employer. Upload your CV on the board's **Your CV** page to make your own (an upload waits for your review in
`profile/import/`). Change shared defaults in `config/settings.yaml` only when the change is meant for every candidate.
The companies to watch start as the shared watchlist, `config/companies.yaml`. Once you save your own list (on the
board's Preferences page, or as `search.companies` in `config/settings.local.yaml`), it replaces the shared watchlist
completely: only your companies are watched, and companies added to the shared file later aren't, until you add them
to your list. Remove `search.companies` from your local Preferences to go back to the shared watchlist.
The Fit score follows your Preferences too: `scoring.fit.weights` (points per part of the score, scaled to add up to
100 when they don't) and `scoring.fit.preferred_signals` (industries and signals you favour, e.g.
`[Healthcare, Marketplace]`; empty by default, so no industry gets a bonus).

## Guardrails (built in, tested)
- Fact bank = `profile/master_profile.yaml` (from your CV). Generated CVs/letters/answers are checked: any number, skill or tool not in the bank is reverted or rejected. Gaps are reported, never added.
- "Remote" alone never qualifies a job. Location restricted to other countries, office/hybrid, relocation or foreign work-authorization requirements → filtered out, with the evidence quoted.
- Sensitive fields (visa, authorization, nationality, salary, relocation, criminal history, attestations) block until *you* answer. Demographics are never auto-filled; marketing opt-ins never ticked.
- Postings with hidden AI instructions are flagged and never auto-applied. No CAPTCHA/login bypass, no duplicate applications, no recruiter messages.

## What can't be automated (by design)
LinkedIn Easy Apply, Workday, iCIMS, Gupy and Wellfound need your account → they go to the manual queue (use `gmj add <url> --jd-file jd.txt` to score and tailor for them). LinkedIn job-alert emails are turned into leads in `data/linkedin_leads.csv`. Scheduled runs only happen while the computer is awake.

## Sites the agent can't read
Some good job sites have no feed the agent may read, or their terms forbid automated reading. Use them by hand:
1. Set up each site's own job alerts (by email), for remote Product roles open to Brazil or LATAM.
2. When an alert brings a good posting, add it with `gmj add <url>` (add `--jd-file jd.txt` if the page can't be
   read). It becomes a Job, scored and tracked like the others.

The sites:
- **Apply Chill**: the best for Brazil and LATAM, but its terms forbid scraping; you chose manual only.
- **Indeed Brasil** (br.indeed.com), **Built In**, **Y Combinator Jobs**, **Work at a Startup**, **Techstars Jobs**:
  their terms ban bots and scrapers.
- **Welcome to the Jungle**: no feed, and it blocks scripts.
- **Dynamite Jobs**: no feed, and its API is closed to automated reading.
- **Wellfound** (the former AngelList Talent), **stealth startups** included: they are ordinary Wellfound listings
  under placeholder names. Applying needs your Wellfound account.

Left out, with the reasons in [docs/research/job-sources.md](docs/research/job-sources.md):
- **We Work Remotely**: applying through it needs a paid plan.
- **Hired**: shut down, folded into LHH in 2024.
- **FlexJobs**: paid, and it refuses scripts.
- **VentureLoop**: paid for the full set, and its terms ban scraping.
- **startup.jobs**, **Fiverr Pro**: a bot check on every page.
- **Upwork**, **Contra**, **Toptal**, **Braintrust**: freelance gigs or vetted networks, not Job postings.
- **GrowthRoles**: marketing and sales roles only.
- **Just Remote**: no Product category, and part of its jobs are paywalled.
- **Landing.jobs**: Europe only, and its API is closed to automated reading.
- **EU-Startups Jobs**: a few dozen jobs, EU only.

## Layout
```
config/    settings.yaml (shared defaults) · settings.local.yaml (your Preferences) · companies.yaml (boards to watch) · keywords.yaml (ATS taxonomy) · ats_models.yaml (what each hiring system is known to do, from docs/research)
profile/   master_cv.pdf · master_profile.yaml (fact bank) · application_answers.yaml · stories.yaml (STAR) · OPEN_QUESTIONS.md
profile.example/   the same files for the fictional example candidate (docs and tests)
src/give_me_jobs/
  sources/   job boards          filters/   eligibility · role · injection      scoring.py   0-100 fit
  cv/        parse · ats · tailor · guard · render                            cover_letter.py
  apply/     fields (what to answer or refuse) · engine (Playwright)          monitor/     email · liveness
  interview/ prep · mock · case      pipeline.py · reports.py · export.py · scheduler.py · cli.py
data/      tracker.db · applications_tracker.xlsx · applications/<Company>/ · reports/ · interviews/ · screenshots/
```
The AI is Claude Code on your Claude subscription by default (`llm.provider: claude_code`; every Claude Code tool is switched off, and `gmj doctor` checks the sign-in). To use an API key, a local model or no AI, change `llm.provider` in `config/settings.local.yaml`.
You can also work interactively: open the folder in Claude Code and use `/daily-run`, `/tailor <id>`, `/interview <id>` (see `CLAUDE.md`; your personal rules go in `CLAUDE.local.md`).

Tests: `uv sync --extra dev` once, then `uv run pytest -q -n auto`. That command runs every test in parallel, about a minute on a laptop, and should pass before a merge. Tests run on the fictional example candidate, including a real browser run against a local Greenhouse-style form. Without parallel workers, or without Chromium, `uv run pytest -q -m "not browser and not slow"` skips the tests that drive a browser or start `gmj` as a separate program. Each run ends with its 15 slowest tests.
