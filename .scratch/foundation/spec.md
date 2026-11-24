# Spec: Foundation — safe to share, runs reliably

Status: ready-for-agent
Order: 1 of 3 (no dependencies; Transparent scores and Job board build on it)

## Problem Statement

The Candidate wants to run the agent on their own Windows machine every weekday and, later, share it with other
Latin American job seekers. Today that isn't possible safely or reliably:

- The setup script picks whatever Python the launcher defaults to. On a machine with an older Python, setup fails on
  the project's minimum version before anything is installed.
- Any `gmj` command whose output is redirected (a log file, a pipe, a scheduled task) crashes on Windows as soon as
  it prints a symbol such as an arrow or a dash, so every scheduled Run would end in an error.
- One test passes offline and fails online because it reaches a real job board.
- The company watchlist contains a board that no longer exists and four boards that return nothing, and the source
  check can't tell "wrong board name" from "no openings right now".
- The agent's AI needs a separate, pay-per-use API key, even though the Candidate already has a Claude subscription
  through Claude Code.
- Personal data (CV, Fact bank, Application answers, stories, personal agent rules, contact details inside tests) is
  mixed with the code, and the project isn't under version control. It can't be versioned, let alone made public,
  without leaking the Candidate's information.
- Nothing runs on a schedule yet.

## Solution

One setup command installs everything the agent needs, including the right Python, without touching an existing
installation's data. Personal data and secrets live only on the Candidate's machine, outside version control, from
the very first commit, as recorded in ADR-0001. The repository ships a fictional example candidate that the tests
run against. The project becomes a git repository whose commits carry a no-reply identity, with a guard that refuses
commits containing the Candidate's personal details.

Output never crashes whatever the console or log encoding. The test suite gives the same result with or without
internet. The watchlist is cleaned and the source check explains empty results. Claude Code, using the Candidate's
subscription, becomes the default AI, with all its tools switched off so a job posting can never make it act. Other AI
options stay selectable. Weekday Runs at 09:00 Brasília time plus the Monday review are installed in dry-run mode.

## User Stories

1. As a Candidate, I want setup to fetch and use a supported Python automatically, so that an older Python on my machine never breaks installation.
2. As a Candidate, I want setup to install the browser automation runtime the agent needs, so that dry-run and assisted applications work right after setup.
3. As a Candidate, I want to re-run setup safely at any time, so that fixing or updating an install never overwrites my personal files.
4. As a Candidate on macOS or Linux, I want the same setup steps as on Windows, so that the instructions are identical everywhere.
5. As a Candidate who already has a Fact bank and Application answers on this machine, I want everything to keep working unchanged after the data split, so that I don't have to redo my profile.
6. As a new Candidate without a profile, I want the agent to tell me that onboarding is needed instead of using example data, so that a fictional person's facts are never sent to an employer.
7. As a maintainer, I want the repository to contain a fictional example candidate, so that anyone can try the agent without my data.
8. As a contributor, I want the tests to run only against the fictional example candidate, so that the suite never depends on, or exposes, a real person's information.
9. As a Candidate, I want my personal agent rules (such as which job titles my mentor approved) in a personal instructions file excluded from git, so that the shared instructions stay generic.
10. As a Candidate, I want my Preferences saved in a local file layered on top of the shared defaults, so that updating the project never conflicts with my choices and my choices are never committed.
11. As a Candidate, I want secrets (AI keys, email password) to stay only in my local environment file, so that they can never be committed.
12. As a Candidate, I want the project to be a git repository from now on, so that every change can be reviewed and undone.
13. As a Candidate, I want commits authored with a GitHub no-reply identity set only for this repository, so that my real email and name never appear in public history and my other projects are untouched.
14. As a Candidate, I want a guard that blocks any commit containing my contact details, personal files or anything that looks like a secret, so that a mistake can't leak my data.
15. As a maintainer, I want the first commit to contain no personal data at all, so that the history never needs rewriting before going public.
16. As a Candidate, I want names, contact details, employer names and achievements from my CV removed from tests, docs and code, so that nothing identifies me outside my personal files.
17. As a Candidate, I want every `gmj` command to work when its output goes to a file, a pipe or a scheduled task, so that scheduled Runs finish and their logs are complete.
18. As a Candidate, I want accented text and symbols in logs and reports to stay readable, so that Portuguese company names and job titles aren't garbled.
19. As a contributor, I want the test suite to give the same result with or without internet, so that a passing run means the code works, not that a website was down.
20. As a Candidate, I want the company watchlist to contain only boards that answer, with wrong board names corrected, so that every Run checks real companies.
21. As a Candidate, I want the source check to say "board not found" or "board found, no open roles right now", so that I know whether to fix a board name or just wait.
22. As a Candidate with a Claude subscription, I want the agent to use Claude Code as its AI by default, so that I don't need a separate paid API key.
23. As a Candidate, I want to switch the AI to an API key, a local or OpenAI-compatible model, or none, so that I can choose cost, privacy and quality myself.
24. As a Candidate, I want the AI to have no ability to run commands, read files or browse while it reads job postings, so that hidden instructions in a posting can never act on my machine.
25. As a Candidate, I want `gmj doctor` to tell me whether Claude Code is installed and signed in, so that I know why AI features are or aren't available.
26. As a Candidate, I want a Run to keep going with rules-based scoring when my Claude usage limit is reached, with a note in the report, so that one busy day doesn't break the routine.
27. As a Candidate, I want mock interviews and every other AI feature to work through Claude Code too, so that the default AI covers the whole tool.
28. As a Candidate, I want weekday Runs at 09:00 Brasília time and a Monday 08:30 weekly review installed for me, so that the search happens without my involvement.
29. As a Candidate, I want scheduled Runs to start in dry-run mode, so that nothing is submitted until I decide to switch.
30. As a Candidate, I want scheduled Runs to find Claude Code even though they start outside my terminal, so that the AI works on schedule.
31. As a Candidate, I want `gmj doctor` to show whether the schedule is installed and when the next Run is, so that I can trust it is running.
32. As a Candidate, I want the README to explain the new setup, the example candidate and the personal-data rule, so that I and others can follow it.

## Implementation Decisions

**Personal data separation (ADR-0001)**
- The locations follow ADR-0001:
  - the personal profile folder (Fact bank, Application answers, stories, cover-letter template, open questions, CV);
  - the personal agent-instructions file;
  - a local Preferences override file;
  - the environment file;
  - the data folder.
  All of them are git-ignored.
- The settings loader deep-merges the local Preferences override on top of the shared defaults. The shared defaults
  file is never written by the agent.
- The fictional example candidate ships as a complete profile folder (Fact bank, Application answers with every
  sensitive field unknown, stories, cover-letter template, CV). It is a different person, so nothing ties it to the
  real Candidate. Its structure and facts are rich enough that every existing guard test has an equivalent:
  fabricated numbers, tools not in the bank, verified equivalents.
- The example is never copied into place as a real Candidate's Fact bank. When the personal profile is missing:
  - setup creates the empty Application answers and the cover-letter template;
  - prepare and apply refuse with an "onboarding needed" message;
  - `gmj doctor` reports it.
- Personal rules move out of the shared agent instructions into the personal instructions file. The shared file
  keeps only generic hard rules and gains: "never commit personal information or secrets".
- The eligibility filter's list of Brazilian cities stays a generic list of large cities.

**Version control**
- The repository is initialised on `main` with a repo-local author identity: the Candidate's GitHub handle and
  GitHub no-reply address.
- `.gitignore` covers every location above.
- The commit guard is a versioned pre-commit hook, activated through repo-local git configuration by setup. It blocks
  a commit when a staged file:
  - is one of the personal paths;
  - contains the Candidate's own name, email or phone, read at commit time from the local Fact bank, so the guard
    itself contains no personal data;
  - contains strings shaped like API keys.
- The first commit holds code, shared defaults, the example candidate, docs (glossary, ADRs, research, agent docs)
  and the `.scratch` specs.

**Setup**
- Setup uses uv. When uv is missing, setup installs it with its official standalone installer.
- The project declares its minimum Python, and uv provides a matching interpreter whatever is installed system-wide.
- A lockfile is committed for reproducible installs.
- Setup steps, idempotent and never overwriting personal files:
  1. Sync dependencies.
  2. Install the Chromium runtime.
  3. Create missing local files from templates.
  4. Configure git: identity and hook path.
  5. Install the schedule.
  6. Run `gmj doctor`.

**Output encoding**
- The CLI entry point reconfigures stdout and stderr to UTF-8 (replacing unencodable characters) before printing
  anything.
- Scheduled-task wrappers also set the interpreter's UTF-8 mode.

**Hermetic tests**
- The test workspace disables the "is this job still open?" check by default.
- That check is covered by its own tests against a fake HTTP responder. No test reaches the internet.

**Watchlist**
- Teachable is removed.
- Nubank, Remote, dLocal and Deel are checked against their public careers pages, then corrected (board name or
  ATS) or kept if correct.
- The source check reports three outcomes: "not found", "ok, 0 open roles" and "ok, N roles".

**Claude Code AI option**
- A new provider, `claude_code`, sits behind the existing AI wrapper and becomes the default.
- It runs Claude Code non-interactively with:
  - the prompt on stdin;
  - the system prompt (including the existing untrusted-data note) passed as Claude Code's system prompt;
  - JSON output;
  - every tool disabled;
  - no session persistence;
  - a neutral working directory, so no project instructions or files are in reach;
  - a timeout.
- The model comes from Preferences as Claude Code model aliases: a main model and a fast one.
- Multi-turn chat (mock interviews) sends the transcript as a single prompt.
- Availability means the executable is found. `gmj doctor` additionally makes one minimal call to confirm sign-in.
- A usage-limit or auth failure raises the existing "AI unavailable" error. The Run falls back to rules-based
  scoring for the rest of that Run and records why.
- The Anthropic API, OpenAI-compatible and "none" providers remain selectable, unchanged.

**Schedule**
- Weekdays at 09:00 and Monday at 08:30, in the America/Sao_Paulo zone (already the defaults), converted to the
  machine's local time as today.
- The Windows wrapper records the Claude Code location found at install time on its PATH, sets UTF-8 mode and logs
  to the data folder.
- Apply mode stays dry run.
- `gmj doctor` reports the schedule status.

## Testing Decisions

- **A good test checks behaviour you can see from outside:** what a command prints and returns, what the tracker
  holds, which files exist. It never checks private helpers or internal call order. The AI is always replaced by a
  fake with fixed answers.
- **Seam 1: the agent's core against a throwaway workspace** built from the fictional example candidate (the
  existing workspace and app fixtures, repointed). Every existing test is migrated to fictional data with the same
  assertions. A new test proves the workspace never reads the personal profile folder.
- **Seam 3: `gmj` run as a real program:**
  - redirected to a file under a legacy Windows code page: the exit code is 0 and the file holds correct UTF-8;
  - `schedule show` on Windows produces wrappers that set UTF-8 mode and the Claude Code path;
  - the Claude Code provider runs against a fake `claude` executable placed first on PATH that records its arguments
    and stdin and replies with canned JSON. Assertions: tools disabled, prompt delivered on stdin, untrusted-data
    note present, JSON parsed, and a simulated usage-limit failure leads to rules-based scoring.
- **Repository hygiene, in a temporary git repo:**
  - tracked files include none of the personal paths;
  - the ignore rules cover them;
  - the pre-commit hook rejects a staged file containing the local Candidate's email, and accepts the same change
    without it.
- **The open-posting check** is tested with a fake HTTP responder for 404, 200 with closed wording, 200 and
  unreachable.
- **Prior art:**
  - the workspace and app fixtures;
  - the fake AI used by the AI-path tests;
  - the real-browser apply test against a local form;
  - the pipeline tests for stages and dedupe.

## Out of Scope

- Onboarding a new candidate (Claude Code `/onboard`, CV upload in the board).
- Eligibility for countries other than Brazil.
- Docker changes.
- Any board or web interface (Job board spec).
- Any scoring change (Transparent scores spec).
- Adding a remote or pushing to GitHub; choosing a licence.
- Switching apply mode beyond dry run.

## Further Notes

- Decisions and vocabulary come from the grilling session of 2026-11-23. Terms follow the glossary; the data rule is
  ADR-0001.
- Re-running setup must be safe on the Candidate's existing install, which already has a personal profile, before
  the files move.
- The Claude Code provider is the base the other two specs use for every AI call. Keep its interface identical to
  the existing providers.
