# Code review: spec/job-board vs main (fdf318b), 2026-11-26

Two reviewers looked at the branch:
- **Standards:** checked it against CLAUDE.md, ADR-0001, the glossary, the conventions in `.scratch/foundation/review.md`
  and `.scratch/transparent-scores/review.md`, and the code-smell baseline.
- **Spec:** checked it against the Job board spec, tickets 01–14, and the implementers' follow-up notes.

The "Fix" lines are the orchestrator's decisions. One implementer applies every **fix**, on `ticket/job-board-review`.

## Standards

ADR-0001 and CLAUDE.md hard rules: no violation. No personal files are in the diff, Preferences are saved only to
`settings.local.yaml`, and sensitive questions are never pre-filled.

**Hard breaches**
1. **Shared test helpers (foundation review; transparent-scores Standards #3).**
   - `_tracked` is copied in 7 test files, `_token` in 5, `_texts` in 4 and `_chromium_ok` in 3.
   - `test_setup_checklist.py` imports from `test_claude_code`.
   - **Fix:** move them into `tests/helpers.py` or fixtures, and stop importing from other test modules.
2. **One accessor per setting (transparent-scores, thresholds).**
   - `preferences.py` restates the 75/65/45 thresholds and bypasses `settings.thresholds`.
   - `board/moves.py` hard-codes `approved_answers.json` instead of calling `actions.reuse_file`.
   - The defaults for the schedule, `max_age_days` (model.py), `max_per_day` (runs.py) and the follow-up delay are each
     restated 2–3 times.
   - **Fix:** one accessor or constant for each, read everywhere.
3. **Internal codes in Candidate text (transparent-scores #2).**
   - `gmj doctor` still prints dotted answer keys, although `checklist._label` already gives plain words.
   - The checklist's fix text shows config keys (`monitor: email_enabled: true`).
   - `answers.NotPersonal` names `paths.answers`.
   - **Fix:** use the plain labels everywhere. The email monitor gets a Preferences field (Spec a1), so its fix becomes
     a link. The answers-file message names the file and says where to change it, in plain words.
4. **Glossary _Avoid_ word.** The help text at cli.py says "pending/manual application". **Fix:** use the glossary words.

**Smells (judgement calls)**
- **Duplicated Code.** **Fix:** keep one of each.
  - Five maps word Application statuses, and their text differs: `wording.py`, `board/model.py` (two), `board/detail.py`
    and `board/moves.py`. **Fix:** one map in `wording.py`.
  - Source names (`detail.py`, `preferences.py`); apply modes (`wording.py`, `preferences.py`); `NOT_INTERESTED`
    (`actions.py`, `model.py`).
  - Card lookup (`detail.py`, `moves.py`); error constants (`server.py`, `letter.py`); `_job` (`actions.py`,
    `cover_letter.py`).
  - YAML write (`answers.py`, `preferences.py`); reused-answers merge (`pipeline.py`, `questions.py`): see Spec c2.
- **Repeated Switches on the AI option's name** (`checklist.py`, `preferences.py` twice, `doctor.py`). This goes against
  the foundation fix "each provider behind one small object". Two `WITHOUT_AI` constants have different text.
  **Fix:** the provider objects carry their label, check and fix text. Keep one `WITHOUT_AI`.
- **Primitive Obsession: the board re-parses free text stored by the pipeline** (`detail.py`, `model.py`,
  `questions.py`). A wording change would break it silently. **Fix:** put each format's writer and parser side by side
  in one module, with a round-trip test. Moving to structured storage is out of scope.
- **Feature Envy: raw SQL on `tracker.conn`** (`model.py`, `search.py`). **Fix:** move it into `Tracker` methods.
- **Mysterious Name.** **Fix:** rename.
  - `now` holds a Cover letter state (`cover_letter.py`, `detail.py`), next to a `now: datetime`.
  - `search._found()` brings back the name the foundation review asked to rename.
  - `found` is both a count and a list of rows in `search.py`.
- **Middle Man.** The three one-line delegates in `server.py` → **Fix:** inline them. The `getattr` dispatch on a
  change name (`cli.py`, `letter.py`) follows the documented `WRITES` table → **Accepted. No change.**
- **Shotgun Surgery / Divergent Change in the shared files.**
  - Each ticket added routes in a different place in `Handler`.
  - `server.py` repeats the same tracker open/close and body-check code.
  - `page.html` has 7 `<script>` blocks; four re-wire `#views button`, and the Preferences block re-implements `api()`.
  - **Fix:** one route table at the top of `Handler`; one helper for tracker access and one for body reading; one
    view switcher and one `api()` in `page.html`.

## Spec

**Missing or partial**
1. **The email monitor can't be fixed from the board.** Story 57: "a link to fix each item"; story 47: "so that I never
   edit configuration files". **Fix:** add an email monitor field to Preferences. The checklist item links to it.
2. **The `search.companies` override isn't documented.** Once saved, it replaces `config/companies.yaml` completely.
   **Fix:** document it in the README and say on the Preferences page that the saved list replaces the shared
   watchlist.
3. **No test reads a move's timeline** (ticket 06: "Every change appears in the timeline"). **Fix:** add one through
   the card-detail timeline.

**Not asked for**
4. **`gmj cover-letter <job>` became `gmj cover-letter show|approve|rewrite|drop <job>`.** The README was updated and no
   slash command used the old form. **Accepted. No change.**
5. **A rewrite unblocks a Job whose required letter couldn't be written,** sending it to Qualified. **Fix:** see c6.
6. **`test_preferences_page.py` adds three real-browser tests,** though "One real-browser smoke test". **Accepted:**
   ticket 10's "works when browser storage is unavailable" needs a real browser. No change beyond the shared helpers.

**Implemented but wrong**
1. **The checklist will rarely go away.** Any empty answer fails it, including optional ones and sensitive ones that
   the glossary says stay "unknown, never guessed". That conflicts with "Hidden once every required item passes".
   **Fix:**
   - The Application answers item fails only when the file is missing or a **required** answer is unknown.
   - Each asked answer is marked required or optional. Required are the contact basics forms always ask; optional are
     preferred name, links and the like.
   - Sensitive answers are never required: left unknown, they become Pending questions, as CLAUDE.md says.
   - The checklist still lists what is unset, without failing.
   - `gmj doctor` uses the same rule.
   - Add a test where optional and sensitive answers are unknown and the checklist hides.
2. **Two stores for one concept: remembered answers override the Preferences page.** `gmj answer --remember` and the
   card's reuse option write `data/approved_answers.json`. `pipeline._approved` and `questions` merge it **over** the
   answers file. Those answers are invisible on the Preferences page (story 51), and an edit there is silently
   ignored. **Fix:**
   - The Application answers file is the one source of truth: remembering an answer saves it there, through
     `answers.save`, under `approved_answers`.
   - The old reuse file is still read, but only as a fallback below the answers file. No data is lost, and
     nothing writes to it any more.
   - Both readers share one function.
   - If the answers file is the fictional example (`NotPersonal`), remembering refuses in plain words, as the page
     does.
3. **Letters sent before this change now show as drafts.** `cover_letter.state` treats a letter with no recorded
   approval as a draft, so Submitted Jobs say "Draft: waiting for your approval". **Fix:** a letter on a Job that already
   has an Application reads as sent with it, never as a draft waiting for approval. Add a migration test with an old
   tracker.
4. **`GET /api/setup` has side effects any website can trigger.** It launches Chromium and, with Claude Code as the AI
   option, makes a real Claude Code call. A cross-site `<img>` GET carries no Origin, and the guard checks only
   writes. This goes against story 6, and each page load spends the Candidate's usage. **Fix:**
   - The live checks run only from a token-guarded POST, which "Check again" calls.
   - The GET returns the last result, kept in memory for the board's lifetime. On first load it runs only the cheap,
     local checks; the AI and browser checks say "not checked yet".
   - Add a test that a GET without the token never calls the AI or the browser.
5. **Moving In process or Closed back into Submitted overwrites the observed confirmation** with "confirmed by you:
   …". **Fix:** keep an existing confirmation. The typed evidence is added to the timeline.
6. **A rewritten letter can sit outside Needs you.** Story 12: "shown in Needs you until I approve the letter".
   **Fix:** every Job with a draft letter before submission is in Needs you, whatever its stage. After a rewrite of a
   missing required letter, the Job waits there for approval.
7. **Console windows may flash when the board runs from the shortcut (unverified).** Ticket 14 asks for no console
   window. **Fix:**
   - Subprocesses the board starts (`schtasks`, `claude`) use `CREATE_NO_WINDOW` on Windows.
   - A schedule saved from the board installs the console interpreter (`python.exe` next to `sys.executable`), as
     setup does, not `pythonw.exe`.

**From the implementers' follow-up notes**
- **Bullet ids in `gmj show`.** `ats_match` prints "Your CV (<bullet id>)". This was already in the base, but it breaks
  the no-codes rule. **Fix:** reuse `board/ats.py`'s rendering in `gmj show`, and update `tests/test_ats_match.py`.
- **Flaky board guard test.** It is non-deterministic by construction: the guard refuses without reading the body, so
  Windows resets the socket. **Fix:** read the body (up to `MAX_BODY`) before refusing.
- **Silent startup errors under `pythonw`** (shortcut). **Fix:** `gmj ui` writes startup errors to a log in `data/`.
  Under `pythonw`, it shows them in a plain-words Windows message box.
- **Signatures changed by 12** (`check()` returning `(works, text)`, `scheduler.check()`): no stale callers.
  **No change.**
- **Daily report doesn't mention letters waiting for approval:** not asked for. **No change.**

## Summary

- **Standards:** 4 hard findings plus about 10 smells. The worst is copied test helpers and restated setting defaults.
- **Spec:** 3 missing, 3 not asked for, 7 wrong, plus 3 follow-ups. The worst is that `GET /api/setup` lets any website
  spend the Candidate's Claude Code usage, followed by the two answer stores.

## Resolution

All **Fix** items applied on `ticket/job-board-review` (e62418f spec fixes, bd43cd5 standards fixes) and merged as
14607b3. Suite: 718 passed (671 before), run twice by the implementer and once by the orchestrator.

Decisions the implementer made where the review left a detail open:
- **c1 required answers:** country, state, city, time zone, current company and current title. Everything else is
  optional, and sensitive answers are never required.
- **c4:** on first load, the AI and browser items say "Not checked" and count as not done. So a set-up Candidate sees
  the checklist once per board launch until they press Check again. An AI option that can't work at all (not
  installed, no key, no address) is still caught without calling it.
- **c3:** a letter on a Job that already has an Application shows a new state, "Sent with the application".
- **c6:** when the timeline can't tell how long a card has been in Needs you, the card shows no time.
- **Wording:** one Application status wording everywhere, e.g. "No Response yet" and "Closed: Rejected".
- **Startup errors:** they are logged to `data/logs/board.log`. Under `pythonw`, a message box says "The Job board
  couldn't start: <why>…".
- **New modules:** `processes.py` (`NO_WINDOW`) and `records.py` (the stored-text formats, each writer next to its
  parser).

Fixed beyond the review:
- `gmj show` printed bullet ids in the Fit explanation too.
- `gmj pending` used the _Avoid_ word "defaults".
- `reports.py` restated the 65 threshold.
- The move "card gone" message now matches the board's wording.

Not verified: no console window flashes on a real desktop (c7). Only the console-Python install path has a test.
