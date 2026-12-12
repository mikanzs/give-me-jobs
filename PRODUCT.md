# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Job seekers looking for remote Product Manager, Senior PM and Product Builder roles open to people living in Brazil
(LATAM), who install this open-source agent on their own computer. Many don't use a terminal: the Job board is their
main screen. They open it on a laptop during the day, on a laptop in the evening or at night after work, and on a
phone away from the desk. Their job: see which Jobs the agent found and how good their chances are, act on what waits
for them (answers, approvals, applications needing their own account), and follow each application to an outcome.

## Product Purpose

give-me-jobs is a local, guard-railed job-search agent: it searches job boards daily, checks real Brazil/LATAM
eligibility, scores each Job against the Candidate's own Fact bank, tailors CVs and cover letters only from that Fact
bank, fills application forms in a real browser, and monitors responses. The Job board (`gmj ui`) shows all of it: every
Job as a row under its stage, before or after submitting, its scores and why, what it needs from the Candidate, and the agent's Runs.
Success: the Candidate understands the state of their search at a glance and spends their time only where the agent
needs them.

## Positioning

An agent that applies for you but never invents anything about you: every claim comes from the Candidate's own Fact
bank, sensitive answers are never guessed, and "Submitted" means a confirmation was observed. Everything runs and stays
on the Candidate's own machine.

## Operating Context

- The Candidate opens the board from a desktop shortcut or `gmj ui`; it runs on 127.0.0.1 only.
- The agent's Runs happen on a schedule (weekdays) or on demand; the board refreshes live while they work.
- A typical day: check what a Run found, answer Pending questions, approve cover letters, move cards after submitting,
  read why a score is what it is.
- Terms (see GLOSSARY.md): Run, Job, Candidate, Fact bank, Fit score, ATS match, Application answers, Apply mode,
  Finish setup, Needs you, Pending question.

## Capabilities and Constraints

- The board is one HTML page served by the Python app: no Node at runtime, no outside requests (no CDN fonts, scripts
  or images), nonce'd inline styles and scripts. Any font or image must ship inside the package.
- Light and dark color schemes both first-class; desktop and phone widths both first-class.
- Personal data never enters version control (ADR-0001); screenshots and demos use the fictional example candidate.
- UI copy is in English, plain words, GLOSSARY terms.

## Evidence on Hand

- The fictional example candidate (`profile.example/`) and sample Jobs (`tests/fixtures/sample_jobs.json`) for demos
  and screenshots. No testimonials, user counts or benchmarks exist; none may be invented.

## Product Principles

1. Clarity first: a Candidate understands the whole state of their search at ease, even with many Jobs.
2. Truth over polish: scores show their reasons, nothing is claimed that wasn't observed.
3. The Candidate decides: sensitive answers, cover letters and submissions wait for them, and the board makes what
   waits obvious.
4. Calm, not gamified: no points, streaks, badges or confetti; motion is subtle and serves understanding.

## Accessibility & Inclusion

- WCAG 2.1 AA: keyboard paths for every action, 4.5:1 text contrast in both schemes, color never the only signal,
  44px targets on touch screens, reduced-motion respected.
- Readers include non-native English speakers: short sentences, plain words.
